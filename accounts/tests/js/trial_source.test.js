// The free trial keeps one set of cards per tab once a card is answered (static/js/trial_source.js).
// Run with: node --test accounts/tests/js/*.test.js  (also run by accounts/tests/test_trial_rule_js.py)
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");

const SOURCE = path.resolve(__dirname, "../../../static/js/trial_source.js");
const GOT_IT = 3;
const hiragana = [{ id: 1, deck_title: "Hiragana" }, { id: 2, deck_title: "Hiragana" }];
const katakana = [{ id: 7, deck_title: "Katakana" }];

function fakeStorage(items = {}) {
  return {
    items,
    getItem: (k) => (k in items ? items[k] : null),
    setItem: (k, v) => { items[k] = String(v); },
    removeItem: (k) => { delete items[k]; },
  };
}

// Opens the trial page in a tab (its storage) with the cards the server sent.
function openPage(storage, served, trial = { size: 2, maxSets: 3 }) {
  const label = { textContent: "From the server" };
  const elements = { "trial-cards": { textContent: JSON.stringify(served) }, "study-label": label };
  Object.assign(global, {
    window: { TRIAL: trial }, sessionStorage: storage, trialRule: require("../../../static/js/trial_rule.js"),
    document: { getElementById: (id) => elements[id] || null },
  });
  delete require.cache[SOURCE];
  require(SOURCE);
  return { source: global.window.trialSource, label };
}

const answerFirst = (source, card) => source.answer(card, { rating: GOT_IT, response_ms: 900, reading_shown: false });
const shownIds = async (source) => (await source.start()).cards.map((c) => c.id);

test("a fresh tab studies the cards the server sent", async () => {
  const { source, label } = openPage(fakeStorage(), hiragana);
  assert.deepStrictEqual(await shownIds(source), [1, 2]);
  assert.strictEqual(source.locked, false);
  assert.strictEqual(label.textContent, "From the server");
});

test("before any answer, other picks give other cards", async () => {
  const tab = fakeStorage();
  openPage(tab, hiragana);
  const { source } = openPage(tab, katakana);
  assert.deepStrictEqual(await shownIds(source), [7]);
});

test("after an answer, other picks bring the same cards and answers back", async () => {
  const tab = fakeStorage();
  await answerFirst(openPage(tab, hiragana).source, hiragana[0]);
  const { source, label } = openPage(tab, katakana);
  assert.strictEqual(source.locked, true);
  assert.deepStrictEqual(await shownIds(source), [1, 2]);
  assert.deepStrictEqual(source.answers().map((a) => a.card), [1]);
  assert.strictEqual(label.textContent, "Hiragana");
});

test("a finished trial stays finished after picking other decks", async () => {
  const tab = fakeStorage();
  const first = openPage(tab, hiragana).source;
  for (const card of hiragana) { await answerFirst(first, card); await answerFirst(first, card); }
  const { source } = openPage(tab, katakana);
  const started = await source.start();
  assert.strictEqual(started.finished, true);
  assert.deepStrictEqual(started.cards, []);
});

test("another tab gets its own trial", async () => {
  await answerFirst(openPage(fakeStorage(), hiragana).source, hiragana[0]);
  const { source } = openPage(fakeStorage(), katakana);
  assert.deepStrictEqual(await shownIds(source), [7]);
});

test("forget clears the tab's trial", async () => {
  const tab = fakeStorage();
  const { source } = openPage(tab, hiragana);
  await answerFirst(source, hiragana[0]);
  source.forget();
  assert.deepStrictEqual(tab.items, {});
});

// Sets ("Later"): the page hands out a deck's first sets; the tab studies the sets it has
// opened. These tests use sets of 2 cards, at most 3 sets.
const deck = [1, 2, 3, 4, 5, 6, 7].map((id) => ({ id, deck_title: "Hiragana" }));

async function learnAll(source, cards) {
  for (const card of cards) { await answerFirst(source, card); await answerFirst(source, card); }
}

async function finishSetAndTapLater(tab) {
  const { source } = openPage(tab, deck);
  await learnAll(source, (await source.start()).cards);
  source.openNextSet();
}

test("a new tab studies only the first set of what the page hands out", async () => {
  const { source } = openPage(fakeStorage(), deck);
  assert.deepStrictEqual(await shownIds(source), [1, 2]);
  assert.strictEqual(source.more(), true);
});

test("after Later, the tab studies the next set and keeps the earlier one", async () => {
  const tab = fakeStorage();
  await finishSetAndTapLater(tab);
  const { source } = openPage(tab, deck);
  assert.deepStrictEqual(await shownIds(source), [3, 4]);
  assert.deepStrictEqual(source.cards().map((c) => c.id), [1, 2, 3, 4]);
  assert.deepStrictEqual(source.fresh().map((c) => c.id), [3, 4]);
  assert.strictEqual(source.answers().length, 4);
});

test("a reload without Later doesn't open another set", async () => {
  const tab = fakeStorage();
  const first = openPage(tab, deck).source;
  await learnAll(first, (await first.start()).cards);
  const { source } = openPage(tab, deck);
  assert.deepStrictEqual(source.cards().map((c) => c.id), [1, 2]);
});

test("Later stops at the last set", async () => {
  const tab = fakeStorage();
  await finishSetAndTapLater(tab);
  await finishSetAndTapLater(tab);
  const { source } = openPage(tab, deck);
  assert.strictEqual(source.cards().length, 6);
  assert.strictEqual(source.more(), false);
});

test("a deck with nothing past the first set offers no Later", () => {
  assert.strictEqual(openPage(fakeStorage(), deck.slice(0, 2)).source.more(), false);
});

test("a new tab starts at one set whatever another tab opened", async () => {
  await finishSetAndTapLater(fakeStorage());
  assert.deepStrictEqual(await shownIds(openPage(fakeStorage(), deck).source), [1, 2]);
});

test("cards from another deck are never added to a tab's trial", async () => {
  const tab = fakeStorage();
  await finishSetAndTapLater(tab);
  const { source } = openPage(tab, [...katakana, ...deck]);
  assert.deepStrictEqual(source.cards().map((c) => c.id), [1, 2, 3, 4]);
});

test("the results count every set the tab studied, not just the last", async () => {
  const tab = fakeStorage();
  await finishSetAndTapLater(tab);
  const { source } = openPage(tab, deck);
  await learnAll(source, (await source.start()).cards);
  assert.deepStrictEqual(source.summary(), { unique: 4, right: 4, forgot: 0, minutes: 1 });
});

test("answers and a reopened set carry each card's progress for the dots", async () => {
  const tab = fakeStorage();
  const first = openPage(tab, hiragana).source;
  assert.strictEqual((await answerFirst(first, hiragana[0])).progress, 1);
  const { source } = openPage(tab, hiragana);
  const cards = (await source.start()).cards;
  assert.deepStrictEqual(cards.map((c) => [c.id, c.progress]), [[1, 1], [2, 0]]);
});
