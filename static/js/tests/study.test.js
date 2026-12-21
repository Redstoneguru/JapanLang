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
  const study = el("div", "study", {}, [el("div", "swipe-tint"), card, ratings, textarea]);
  const others = ["bar", "counter", "summary", "nudge-slot", "connection-banner"].map((id) => el("div", id));
  others.push(el("p", "learn-tip", { hidden: true }));
  doc.body.append(quit, box, study, done, ...others);
}

// A source whose answers wait until the test settles them, like a slow server.
function slowSource(cards, { requeue = () => false, progress } = {}) {
  const src = { notes: true, answers: [], ends: [], leaves: [], waiting: [] };
  src.start = () => Promise.resolve({ session: 42, cards: cards.map((c) => ({ ...c })) });
  src.answer = (card, answer) => new Promise((resolve, reject) => {
    src.answers.push({ card: card.id, ...answer });
    const reply = () => {
      const counted = progress ? { progress: progress(card, answer) } : {}; // first: requeue may read it
      return { requeue: requeue(card, answer), ...counted };
    };
    src.waiting.push({ ok: () => resolve(reply()), fail: () => reject(new Error("offline")) });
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

async function open({ source, mode = "new", deckId = null, autoReading = false, storage, setTimeout, withProgress = false, withResults = false, sessionStorage, page = () => {} } = {}) {
  const doc = new FakeDocument();
  studyPage(doc);
  page(doc); // a test's own changes to the page, before the script runs
  const mounts = [];
  const ctx = browserContext(doc, { cardNotes: { mount: (...args) => mounts.push(args) }, ...(setTimeout ? { setTimeout } : {}) });
  if (storage) ctx.localStorage = storage;
  if (sessionStorage) ctx.sessionStorage = sessionStorage;
  ctx.location = { assigned: [], assign(url) { this.assigned.push(url); } };
  ctx.STUDY = { deckId, mode, source };
  doc.getElementById("auto-reading").defaultChecked = autoReading;
  runScript(ctx, "api.js");
  runScript(ctx, "study_prefs.js");
  runScript(ctx, "card_swipe.js");
  if (withProgress) runScript(ctx, "new_card_progress.js");
  if (withResults) runScript(ctx, "session_results.js");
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

test("the review bar moves only when a card is finished, not when it's forgotten", async () => {
  const due = CARDS.slice(0, 2).map((c) => ({ ...c, is_new: false }));
  const source = quickSource(due, { requeue: (c, a) => a.rating === 1 });
  const page = await open({ source, mode: "review" });
  assert.strictEqual(page.$("bar").style.width, "0%");
  await page.answer("1");
  assert.strictEqual(page.$("bar").style.width, "0%");
  await page.answer("2");
  assert.strictEqual(page.$("bar").style.width, "50%");
  await page.answer("1");
  assert.strictEqual(page.$("bar").style.width, "50%");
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
  ctx.api = { post: (url, body) => { bodies.push(body); return Promise.resolve(url === "/api/study/" ? { session: 7, cards: CARDS.map((c) => ({ ...c })) } : {}); } };
  ctx.withRetry = (send) => send();
  runScript(ctx, "study.js");
  await flush();
  doc.key(" "); doc.key("2"); await flush();
  assert.match(bodies[1].client_id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});

// ---------- swiping (card_swipe.js) ----------
function swipe(card, toX) {
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  card.dispatch("pointermove", { clientX: (100 + toX) / 2, clientY: 100, timeStamp: 100 });
  card.dispatch("pointermove", { clientX: toX, clientY: 100, timeStamp: 200 });
  card.dispatch("pointerup", { clientX: toX, clientY: 100, timeStamp: 300 });
}

// A real tap: the pointer goes down before the click.
function tap(card) {
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  card.click();
}

async function openWithTimers(source) {
  const timers = [];
  const page = await open({ source, setTimeout: (fn) => timers.push(fn) });
  page.runTimers = async () => { while (timers.length) timers.shift()(); await flush(); };
  return page;
}

test("swiping a flipped card right is Got it, left is Forgot", async () => {
  const source = quickSource(CARDS);
  const page = await openWithTimers(source);
  tap(page.$("card"));
  swipe(page.$("card"), 400);
  await page.runTimers();
  tap(page.$("card"));
  swipe(page.$("card"), -300);
  await page.runTimers();
  assert.deepStrictEqual(source.answers.map((a) => a.rating), [3, 1]);
});

test("a finger tap flips the card even when the browser sends no click", async () => {
  const page = await openWithTimers(quickSource(CARDS));
  const card = page.$("card");
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0, pointerType: "touch" });
  card.dispatch("pointerup", { clientX: 101, clientY: 101, timeStamp: 80, pointerType: "touch" });
  assert.ok(card.classList.contains("flipped"));
  card.click(); // when the click does come, it changes nothing
  assert.ok(card.classList.contains("flipped") && page.$("ratings").classList.contains("show"));
});

test("the click that ends a swipe doesn't flip the next card", async () => {
  const source = quickSource(CARDS);
  const page = await openWithTimers(source);
  page.$("card").click();
  swipe(page.$("card"), 400);
  page.$("card").click(); // the browser's click after pointerup
  await page.runTimers();
  assert.ok(!page.$("card").classList.contains("flipped"));
});

test("an unflipped card doesn't swipe", async () => {
  const source = quickSource(CARDS);
  const page = await openWithTimers(source);
  swipe(page.$("card"), 400);
  await page.runTimers();
  assert.strictEqual(source.answers.length, 0);
});

test("a key pressed while a swiped card flies off answers it once, not twice", async () => {
  const source = quickSource(CARDS);
  const page = await openWithTimers(source);
  page.$("card").click();
  swipe(page.$("card"), 400);
  page.doc.key("1");
  await page.runTimers();
  assert.deepStrictEqual(source.answers.map((a) => [a.card, a.rating]), [[source.answers[0].card, 1]]);
});

// ---------- New vs Review: dots and a learned counter in New only (new_card_progress.js) ----------
// Like the server: Got it twice in a row learns a card, Forgot starts it over; unlearned cards come back.
function learningSource(cards) {
  const streaks = new Map();
  const progress = (card, a) => {
    const n = a.rating === 3 ? Math.min(2, (streaks.get(card.id) || 0) + 1) : 0;
    streaks.set(card.id, n);
    return n;
  };
  return quickSource(cards, { progress, requeue: (card) => streaks.get(card.id) < 2 });
}

test("a New session shows dots on the card and counts cards learned", async () => {
  const source = learningSource(CARDS.slice(0, 2));
  const page = await open({ source, mode: "new", withProgress: true });
  assert.match(page.$("badge").innerHTML, /learn-badge/);
  assert.match(page.$("badge").innerHTML, />New</);
  assert.strictEqual(page.$("counter").textContent, "0 of 2 learned");
  await page.answer("2");
  assert.strictEqual(page.$("bar").style.width, "25%");
});

test("in a New session a card comes back with one dot until it's learned, and the counter goes up", async () => {
  const source = learningSource(CARDS.slice(0, 1));
  const page = await open({ source, mode: "new", withProgress: true });
  await page.answer("2");
  assert.match(page.$("badge").innerHTML, /1 more to go/);
  assert.strictEqual(page.$("learn-tip").hidden, false);
  assert.strictEqual(page.$("counter").textContent, "0 of 1 learned");
  await page.answer("2");
  assert.strictEqual(page.$("counter").textContent, "Done");
});

test("a Review session keeps the cards-left counter, with no dots and no tip", async () => {
  const due = CARDS.slice(0, 2).map((c) => ({ ...c, is_new: false, progress: 0 })); // as the server sends them
  const source = quickSource(due, { requeue: (c, a) => a.rating === 1 });
  const page = await open({ source, mode: "review", withProgress: true });
  assert.strictEqual(page.$("badge").innerHTML, "");
  assert.strictEqual(page.$("counter").textContent, "2 left");
  await page.answer("1");
  await page.answer("2");
  assert.ok(!/learn-badge/.test(page.$("badge").innerHTML));
  assert.strictEqual(page.$("learn-tip").hidden, true);
  assert.match(page.$("counter").textContent, /left$/);
});

// ---------- reviews run straight on into new cards ----------
const newWaiting = (doc) => { doc.getElementById("done").dataset.continue = "/study/?mode=new"; };
const due = (cards) => cards.map((c) => ({ ...c, is_new: false }));

test("the end of a Review session with new cards waiting goes straight on to them", async () => {
  const source = quickSource(due(CARDS.slice(0, 2)));
  const page = await open({ source, mode: "review", page: newWaiting });
  await page.answer("2");
  await page.answer("2");
  await flush();
  assert.deepStrictEqual(page.ctx.location.assigned, ["/study/?mode=new&reviewed=2"]);
  assert.deepStrictEqual(source.ends, [42]);
  assert.strictEqual(page.$("done").hidden, true);
});

test("without new cards waiting, a Review session ends on its results as before", async () => {
  const source = quickSource(due(CARDS.slice(0, 1)));
  const page = await open({ source, mode: "review" });
  await page.answer("2");
  await flush();
  assert.deepStrictEqual(page.ctx.location.assigned, []);
  assert.strictEqual(page.$("done").hidden, false);
});

test("a New session never runs on anywhere", async () => {
  const source = quickSource(CARDS.slice(0, 1));
  const page = await open({ source, mode: "new", page: newWaiting });
  await page.answer("2");
  await flush();
  assert.deepStrictEqual(page.ctx.location.assigned, []);
});

test("the New session's 'reviews done' line goes once the first card is answered", async () => {
  const addLine = (doc) => doc.body.append(doc.create("p", { id: "mode-switch" }));
  const page = await open({ source: quickSource(CARDS), mode: "new", page: addLine });
  assert.strictEqual(page.$("mode-switch").hidden, false);
  await page.answer("2");
  assert.strictEqual(page.$("mode-switch").hidden, true);
});

// ---------- the results at the end (session_results.js) ----------
const resultsSlots = (doc) => {
  const done = doc.getElementById("done");
  done.append(doc.create("p", { id: "done-headline" }), doc.create("div", { id: "results", hidden: true }));
};

test("a finished New session shows the new cards learned and the streak", async () => {
  const source = learningSource(CARDS.slice(0, 2));
  source.end = () => Promise.resolve({ duration_seconds: 120, nudge: null, streak: 2 });
  const page = await open({ source, mode: "new", withProgress: true, withResults: true, page: resultsSlots });
  await page.answer("1");
  for (let i = 0; i < 6 && page.$("done").hidden; i++) await page.answer("2");
  assert.strictEqual(page.$("done").hidden, false);
  const html = page.$("results").innerHTML;
  assert.match(html, /<b>2<\/b><span>new cards<\/span>/);
  assert.match(html, /🔥 2<\/b><span>day streak/);
});

test("a finished Review session shows the share remembered first try", async () => {
  const source = quickSource(due(CARDS.slice(0, 2)), { requeue: (c, a) => a.rating === 1 && c.id === 1 });
  const page = await open({ source, mode: "review", withResults: true, page: resultsSlots });
  for (let i = 0; i < 4 && page.$("done").hidden; i++) await page.answer(page.front() === "あ" && i === 0 ? "1" : "2");
  assert.match(page.$("results").innerHTML, /\d+%<\/b><span>remembered<\/span>/);
  assert.ok(!/new card/.test(page.$("results").innerHTML));
});

test("without the results script, the old tiles still show", async () => {
  const page = await open({ source: quickSource(CARDS.slice(0, 1)) });
  await page.answer("2");
  await flush();
  assert.match(page.$("summary").innerHTML, /cards studied/);
});

// ---------- reviews then new cards: the review part waits in the tab for one recap ----------
function tabStorage(values = {}) {
  return { values, getItem: (k) => (k in values ? values[k] : null), setItem(k, v) { values[k] = String(v); }, removeItem(k) { delete values[k]; } };
}

// A study page with the results slots and this tab's sessionStorage, plus any other page changes.
const openWith = (tab, opts, more = () => {}) =>
  open({ ...opts, withResults: true, sessionStorage: tab, page: (doc) => { resultsSlots(doc); more(doc); } });

test("running on from reviews saves the review part for the New session's results", async () => {
  const tab = tabStorage();
  const source = quickSource(due(CARDS.slice(0, 2)), { requeue: (c, a) => a.rating === 1 });
  const page = await openWith(tab, { source, mode: "review" }, newWaiting);
  await page.answer("1");
  for (let i = 0; i < 4 && !page.ctx.location.assigned.length; i++) await page.answer("2");
  await flush();
  const saved = JSON.parse(tab.values["jl-review-recap"]);
  assert.strictEqual(saved.reviewed, 2);
  assert.strictEqual(saved.remembered, 50);
});

test("the New session after reviews shows one recap of both, and clears it", async () => {
  const tab = tabStorage({ "jl-review-recap": JSON.stringify({ reviewed: 12, remembered: 92, at: Date.now() }) });
  const withLine = (doc) => doc.body.append(doc.create("p", { id: "mode-switch" }));
  const page = await openWith(tab, { source: learningSource(CARDS.slice(0, 1)), mode: "new", withProgress: true }, withLine);
  await page.answer("2");
  await page.answer("2");
  await flush();
  assert.match(page.$("results").innerHTML, /92%<\/b><span>remembered<\/span>/);
  assert.match(page.$("results").innerHTML, /<b>1<\/b><span>new card<\/span>/);
  assert.strictEqual(tab.values["jl-review-recap"], undefined);
});

test("a New session on its own ignores (and clears) a recap left from an abandoned sitting", async () => {
  const tab = tabStorage({ "jl-review-recap": JSON.stringify({ reviewed: 3, remembered: 50, at: Date.now() }) });
  const page = await openWith(tab, { source: learningSource(CARDS.slice(0, 1)), mode: "new", withProgress: true });
  await page.answer("2");
  await page.answer("2");
  await flush();
  assert.ok(!/50%/.test(page.$("results").innerHTML));
  assert.strictEqual(tab.values["jl-review-recap"], undefined);
});
