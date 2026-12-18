// Run with: node --test static/js/tests/*.test.js
// The study page (study.js) on a fake DOM, with a fake source in place of the server.
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript, flush } = require("./fake_dom.js");

const CARDS = [
  { id: 1, front: "あ", reading: "a", back: "a", notes: "", my_note: "", is_new: true, deck_title: "Hiragana" },
  { id: 2, front: "猫", reading: "ねこ", back: "cat", notes: "", my_note: "", is_new: true, deck_title: "Vocab" },
  { id: 3, front: "犬", reading: "", back: "dog", notes: "", my_note: "", is_new: true, deck_title: "Vocab" },
];

function studyPage(doc) {
  const el = (tag, id, props = {}, kids = []) => doc.create(tag, { id, ...props }, kids);
  const ratings = el("div", "ratings", {}, [
    el("button", "forgot", { dataset: { rating: "1" } }), el("button", "got-it", { dataset: { rating: "3" } }),
  ]);
  const done = el("div", "done", { hidden: true }, [doc.create("div", { className: "big" }), doc.create("p")]);
  const ids = ["front", "front-reading", "reading", "back", "notes", "badge", "deck-label", "my-note"];
  const card = el("div", "card", {}, ids.map((id) => el("div", id)));
  const box = el("input", "auto-reading", { type: "checkbox" });
  const quit = el("a", "quit", { attrs: { href: "/" } });
  const textarea = el("textarea", "note-box");
  const study = el("div", "study", {}, [card, ratings, textarea]);
  const others = ["bar", "counter", "summary", "nudge-slot", "connection-banner"].map((id) => el("div", id));
  doc.body.append(quit, box, study, done, ...others);
}

// A source whose answers wait until the test settles them, like a slow server.
function slowSource(cards, { requeue = () => false } = {}) {
  const src = { notes: true, answers: [], ends: [], leaves: [], waiting: [] };
  src.start = () => Promise.resolve({ session: 42, cards: cards.map((c) => ({ ...c })) });
  src.answer = (card, answer) => new Promise((resolve, reject) => {
    src.answers.push({ card: card.id, ...answer });
    src.waiting.push({ ok: () => resolve({ requeue: requeue(card, answer) }), fail: () => reject(new Error("offline")) });
  });
  src.settleAll = async () => { while (src.waiting.length) { src.waiting.shift().ok(); await flush(); } };
  src.end = (session) => { src.ends.push(session); return Promise.resolve({ duration_seconds: 120, nudge: null }); };
  src.leave = (session) => src.leaves.push(session);
  return src;
}

// A source that answers straight away.
function quickSource(cards, opts = {}) {
  const src = slowSource(cards, opts);
  const answer = src.answer;
  src.answer = (card, a) => { const p = answer(card, a); src.waiting.shift().ok(); return p; };
  return src;
}

async function open({ source, mode = "new", deckId = null, autoReading = false, storage } = {}) {
  const doc = new FakeDocument();
  studyPage(doc);
  const mounts = [];
  const ctx = browserContext(doc, { cardNotes: { mount: (...args) => mounts.push(args) } });
  if (storage) ctx.localStorage = storage;
  ctx.STUDY = { deckId, mode, source };
  doc.getElementById("auto-reading").defaultChecked = autoReading;
  runScript(ctx, "api.js");
  runScript(ctx, "study_prefs.js");
  runScript(ctx, "study.js");
  await flush();
  const $ = (id) => doc.getElementById(id);
  const answer = async (key) => { doc.key(" "); doc.key(key); await flush(); };
  return { doc, ctx, $, mounts, answer, front: () => $("front").textContent };
}

test("the first card shows with how many are left", async () => {
  const page = await open({ source: quickSource(CARDS) });
  assert.ok(CARDS.some((c) => c.front === page.front()));
  assert.strictEqual(page.$("counter").textContent, "3 left");
  assert.ok(!page.$("card").classList.contains("flipped"));
});

test("answers before the card is flipped are ignored", async () => {
  const source = quickSource(CARDS);
  const page = await open({ source });
  page.doc.key("2");
  await flush();
  assert.strictEqual(source.answers.length, 0);
});

test("Space flips, 2 / → is Got it and 1 / ← is Forgot", async () => {
  const source = quickSource(CARDS);
  const page = await open({ source });
  page.doc.key(" ");
  assert.ok(page.$("card").classList.contains("flipped") && page.$("ratings").classList.contains("show"));
  page.doc.key("ArrowRight");
  await flush();
  await page.answer("1");
  await page.answer("ArrowLeft");
  assert.deepStrictEqual(source.answers.map((a) => a.rating), [3, 1, 1]);
  assert.ok(source.answers.every((a) => a.session === 42 && a.response_ms >= 0));
});

test("clicking a rating button answers", async () => {
  const source = quickSource(CARDS);
  const page = await open({ source });
  page.$("card").click();
  page.$("got-it").click();
  await flush();
  assert.deepStrictEqual(source.answers.map((a) => a.rating), [3]);
});

test("a card the server sends back comes up again, and counts as left meanwhile", async () => {
  const source = quickSource(CARDS.slice(0, 1), { requeue: (c, a) => a.rating === 1 });
  const page = await open({ source });
  await page.answer("1");
  assert.strictEqual(page.front(), "あ");
  assert.strictEqual(page.$("counter").textContent, "1 left");
  await page.answer("2");
  assert.strictEqual(page.$("counter").textContent, "Done");
});

test("a requeued card no longer says New", async () => {
  const source = quickSource(CARDS.slice(0, 1), { requeue: () => source.answers.length === 1 });
  const page = await open({ source });
  assert.match(page.$("badge").innerHTML, /New/);
  await page.answer("2");
  assert.strictEqual(page.$("badge").innerHTML, "");
});

test("an answer still being saved counts as left, so the counter never jumps back up", async () => {
  const source = slowSource(CARDS);
  const page = await open({ source });
  await page.answer("2");
  assert.strictEqual(page.$("counter").textContent, "3 left");
  await source.settleAll();
  assert.strictEqual(page.$("counter").textContent, "2 left");
});

test("the last card can't be answered twice while its answer is being saved", async () => {
  const source = slowSource(CARDS.slice(0, 1), { requeue: () => source.answers.length === 1 });
  const page = await open({ source });
  page.doc.key(" ");
  page.doc.key("2");
  page.doc.key("2"); // a double tap, or the key held down
  await flush();
  assert.strictEqual(source.answers.length, 1);
  await source.settleAll();
  assert.strictEqual(page.front(), "あ"); // the server sent it back: it's shown again, unflipped
  assert.ok(!page.$("card").classList.contains("flipped"));
});

test("the last card's double tap doesn't end the session over a card that's coming back", async () => {
  const source = slowSource(CARDS.slice(0, 1), { requeue: () => source.answers.length === 1 });
  const page = await open({ source });
  page.doc.key(" ");
  page.doc.key("2");
  page.doc.key("2");
  await source.settleAll();
  assert.strictEqual(page.$("done").hidden, true);
});

test("R shows the reading before flipping, and the answer says so", async () => {
  const source = quickSource(CARDS.slice(1, 2));
  const page = await open({ source });
  assert.strictEqual(page.$("front-reading").hidden, true);
  page.doc.key("r");
  assert.strictEqual(page.$("front-reading").textContent, "ねこ");
  await page.answer("2");
  assert.strictEqual(source.answers[0].reading_shown, true);
});

test("R after flipping doesn't count as a hint", async () => {
  const source = quickSource(CARDS.slice(1, 2));
  const page = await open({ source });
  page.doc.key(" ");
  page.doc.key("r");
  page.doc.key("2");
  await flush();
  assert.strictEqual(source.answers[0].reading_shown, false);
});

test("Cmd+R reloads the page rather than showing the reading", async () => {
  const source = quickSource(CARDS.slice(1, 2));
  const page = await open({ source });
  page.doc.key("r", undefined, { metaKey: true });
  assert.strictEqual(page.$("front-reading").hidden, true);
});

test("a card with no reading is never logged as hinted", async () => {
  const source = quickSource(CARDS.slice(2, 3));
  const page = await open({ source, autoReading: true });
  page.doc.key("r");
  await page.answer("2");
  assert.strictEqual(source.answers[0].reading_shown, false);
});

test("Always show reading shows it on every card and logs it", async () => {
  const source = quickSource(CARDS.slice(1, 2));
  const page = await open({ source, autoReading: true });
  assert.strictEqual(page.$("front-reading").textContent, "ねこ");
  await page.answer("2");
  assert.strictEqual(source.answers[0].reading_shown, true);
});

test("ticking Always show reading mid-card shows it at once", async () => {
  const source = quickSource(CARDS.slice(1, 2));
  const page = await open({ source });
  const box = page.$("auto-reading");
  box.checked = true;
  box.dispatch("change");
  assert.strictEqual(page.$("front-reading").hidden, false);
});

test("typing in a note doesn't answer or flip the card", async () => {
  const source = quickSource(CARDS);
  const page = await open({ source });
  page.doc.key(" ");
  const typing = page.doc.key("2", page.$("note-box"));
  page.doc.key(" ", page.$("note-box"));
  await flush();
  assert.strictEqual(source.answers.length, 0);
  assert.strictEqual(typing.defaultPrevented, false);
});

test("Enter or Space on a focused button presses that button", async () => {
  const page = await open({ source: quickSource(CARDS) });
  page.doc.key(" ");
  for (const key of ["Enter", " "]) {
    assert.strictEqual(page.doc.key(key, page.$("forgot")).defaultPrevented, false, key);
  }
});

test("Enter on the focused End link follows it", async () => {
  const page = await open({ source: quickSource(CARDS) });
  assert.strictEqual(page.doc.key("Enter", page.$("quit")).defaultPrevented, false);
});

test("Space on the focused card still flips it", async () => {
  const page = await open({ source: quickSource(CARDS) });
  const event = page.doc.key(" ", page.$("card"));
  assert.ok(event.defaultPrevented && page.$("card").classList.contains("flipped"));
});

test("card text is shown as text, never as HTML", async () => {
  const evil = [{ ...CARDS[0], front: "<img src=x onerror=alert(1)>", back: "<b>x</b>" }];
  const page = await open({ source: quickSource(evil) });
  assert.strictEqual(page.front(), "<img src=x onerror=alert(1)>");
  assert.strictEqual(page.$("front").innerHTML, "");
});

test("long fronts get the smaller style", async () => {
  const page = await open({ source: quickSource([{ ...CARDS[0], front: "おはようございます" }]) });
  assert.ok(page.$("front").classList.contains("long"));
});

test("the deck name shows in mixed sessions, not on one deck's practice", async () => {
  const mixed = await open({ source: quickSource(CARDS.slice(0, 1)) });
  assert.strictEqual(mixed.$("deck-label").textContent, "Hiragana");
  const practice = await open({ source: quickSource(CARDS.slice(0, 1)), mode: "practice", deckId: 7 });
  assert.strictEqual(practice.$("deck-label").textContent, "");
});

test("the note editor is mounted for each card, but not for the free trial", async () => {
  const page = await open({ source: quickSource(CARDS) });
  assert.strictEqual(page.mounts.length, 1);
  const trial = quickSource(CARDS);
  trial.notes = false;
  assert.strictEqual((await open({ source: trial })).mounts.length, 0);
});

test("the summary counts cards, right first try and Forgots", async () => {
  const source = quickSource(CARDS.slice(0, 2), { requeue: (c, a) => a.rating === 1 });
  const page = await open({ source });
  const first = page.front();
  await page.answer("1"); // the first card: Forgot, comes back
  while (page.$("done").hidden) await page.answer("2");
  const text = page.$("summary").innerHTML;
  assert.match(text, /<div class="value">2<\/div><div class="label">cards studied/);
  assert.match(text, /50%/);
  assert.match(text, /<div class="value">1<\/div><div class="label">times “Forgot”/);
  assert.match(text, /2 min/); // from the server's duration
  assert.deepStrictEqual(source.ends, [42]);
  assert.ok(first);
});

test("finishing fires study:finished with the results", async () => {
  const page = await open({ source: quickSource(CARDS.slice(0, 1)) });
  await page.answer("2");
  const event = page.doc.events.find((e) => e.type === "study:finished");
  assert.deepStrictEqual({ ...event.detail }, { unique: 1, right: 1, forgot: 0, minutes: 2 });
});

test("a nudge from the server shows, escaped", async () => {
  const source = quickSource(CARDS.slice(0, 1));
  source.end = () => Promise.resolve({ duration_seconds: 60, nudge: { text: "<b>Hi</b>", url: "/book/", cta: "Book" } });
  const page = await open({ source });
  await page.answer("2");
  assert.strictEqual(page.$("nudge-slot").hidden, false);
  assert.match(page.$("nudge-slot").innerHTML, /&lt;b&gt;Hi&lt;\/b&gt;/);
});

test("an answer that can't be saved says so", async () => {
  const source = slowSource(CARDS);
  const page = await open({ source });
  await page.answer("2");
  source.waiting.shift().fail();
  await flush();
  await flush();
  assert.strictEqual(page.$("connection-banner").hidden, false);
  assert.match(page.$("connection-banner").textContent, /couldn't be saved/);
});

test("nothing to study says why, for each mode", async () => {
  for (const [mode, words] of [["new", /today's limit/], ["review", /Nothing is due/], ["practice", /No learned cards/]]) {
    const page = await open({ source: quickSource([]), mode });
    assert.match(page.$("done").querySelector("p").textContent, words, mode);
    assert.strictEqual(page.$("study").hidden, true);
  }
});

test("a refused start shows the server's reason", async () => {
  const source = quickSource(CARDS);
  source.start = () => Promise.reject(new Error("Finish your due reviews before extra practice."));
  const page = await open({ source, mode: "practice", deckId: 3 });
  assert.match(page.$("done").querySelector("p").textContent, /Finish your due reviews/);
});

test("an already-finished source goes straight to the results", async () => {
  const source = quickSource([]);
  source.start = () => Promise.resolve({ session: null, cards: [], finished: true });
  source.summary = () => ({ unique: 5, right: 4, forgot: 1, minutes: 3 });
  const page = await open({ source });
  assert.match(page.$("summary").innerHTML, /80%/);
});

test("leaving mid-session records the end; leaving after finishing doesn't", async () => {
  const source = quickSource(CARDS.slice(0, 1));
  const page = await open({ source });
  page.ctx.fire("pagehide");
  assert.deepStrictEqual(source.leaves, [42]);
  await page.answer("2");
  page.ctx.fire("pagehide");
  assert.deepStrictEqual(source.leaves, [42]);
});

// The real server source: each answer gets one client_id, sent again unchanged on a retry.
async function openWithServer() {
  const doc = new FakeDocument();
  studyPage(doc);
  const posts = [];
  const ctx = browserContext(doc, { cardNotes: { mount() {} }, crypto: require("node:crypto").webcrypto });
  ctx.STUDY = { deckId: null, mode: "new" };
  runScript(ctx, "study_prefs.js");
  ctx.api = { post: (url, body) => { posts.push({ url, body }); return Promise.resolve(url === "/api/study/" ? { session: 7, cards: CARDS.map((c) => ({ ...c })) } : {}); } };
  ctx.withRetry = async (send) => { await send(); return send(); }; // as if the first reply was lost
  runScript(ctx, "study.js");
  await flush();
  return { doc, answers: () => posts.filter((p) => p.url === "/api/reviews/").map((p) => p.body) };
}

test("a retried answer carries the same client_id; the next answer a new one", async () => {
  const page = await openWithServer();
  for (const key of ["2", "2"]) { page.doc.key(" "); page.doc.key(key); await flush(); }
  const [first, retry, second] = page.answers();
  assert.match(first.client_id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.strictEqual(retry.client_id, first.client_id);
  assert.notStrictEqual(second.client_id, first.client_id);
});

test("without crypto.randomUUID the id is still a version 4 UUID", async () => {
  const { webcrypto } = require("node:crypto");
  const doc = new FakeDocument();
  studyPage(doc);
  const bodies = [];
  const ctx = browserContext(doc, { cardNotes: { mount() {} }, crypto: { getRandomValues: (a) => webcrypto.getRandomValues(a) } });
  ctx.STUDY = { deckId: null, mode: "new" };
  runScript(ctx, "study_prefs.js");
  ctx.api = { post: (url, body) => { bodies.push(body); return Promise.resolve(url === "/api/study/" ? { session: 7, cards: CARDS } : {}); } };
  ctx.withRetry = (send) => send();
  runScript(ctx, "study.js");
  await flush();
  doc.key(" "); doc.key("2"); await flush();
  assert.match(bodies[1].client_id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});
