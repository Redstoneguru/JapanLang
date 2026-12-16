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
function openPage(storage, served) {
  const label = { textContent: "From the server" };
  const elements = { "trial-cards": { textContent: JSON.stringify(served) }, "study-label": label };
  Object.assign(global, {
    window: {}, sessionStorage: storage, trialRule: require("../../../static/js/trial_rule.js"),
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
