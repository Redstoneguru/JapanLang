// Run with: node --test static/js/tests/*.test.js
// The end-of-session results (session_results.js): a few stat tiles, rendered into a fake element.
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript } = require("./fake_dom.js");

function setup() {
  const doc = new FakeDocument();
  const resultsEl = doc.create("div", { id: "results", hidden: true });
  const headlineEl = doc.create("p", { id: "done-headline" });
  const ctx = browserContext(doc);
  runScript(ctx, "api.js"); // escapeHtml
  runScript(ctx, "session_results.js");
  const results = new ctx.SessionResults({ resultsEl, headlineEl });
  return { results, resultsEl, headlineEl, SessionResults: ctx.SessionResults };
}

const tilesOf = (html) => (html.match(/<div class="is-\w+">/g) || []).map((t) => t.slice(15, -2));

test("a New session: new cards learned and the streak, nothing else", () => {
  const { results, resultsEl, headlineEl } = setup();
  results.render({ mode: "new", learned: 5, remembered: 80, streak: 3 });
  assert.deepStrictEqual(tilesOf(resultsEl.innerHTML), ["new", "streak"]);
  assert.match(resultsEl.innerHTML, /<b>5<\/b><span>new cards<\/span>/);
  assert.match(resultsEl.innerHTML, /<b>🔥 3<\/b><span>day streak<\/span>/);
  assert.strictEqual(resultsEl.hidden, false);
  assert.strictEqual(headlineEl.hidden, true);
});

test("one new card is singular", () => {
  const { results, resultsEl } = setup();
  results.render({ mode: "new", learned: 1, remembered: 100 });
  assert.match(resultsEl.innerHTML, /<b>1<\/b><span>new card<\/span>/);
});

test("a Review session: the share remembered, counted up from its number", () => {
  const { results, resultsEl } = setup();
  results.render({ mode: "review", learned: 0, remembered: 92, streak: 1 });
  assert.deepStrictEqual(tilesOf(resultsEl.innerHTML), ["review", "streak"]);
  assert.match(resultsEl.innerHTML, /<b data-count="92">92%<\/b><span>remembered<\/span>/);
});

test("Practice shows the share remembered too", () => {
  const { results, resultsEl } = setup();
  results.render({ mode: "practice", learned: 0, remembered: 75 });
  assert.deepStrictEqual(tilesOf(resultsEl.innerHTML), ["review"]);
});

test("reviews then new cards: remembered, new cards and the streak", () => {
  const { results, resultsEl } = setup();
  results.render({ mode: "new", learned: 5, remembered: 100, streak: 2, review: { reviewed: 3, remembered: 67 } });
  assert.deepStrictEqual(tilesOf(resultsEl.innerHTML), ["review", "new", "streak"]);
  assert.match(resultsEl.innerHTML, /67%/);
  assert.ok(!/100%/.test(resultsEl.innerHTML));
});

test("no streak (none yet, or none from the server) means no streak tile", () => {
  const { results, resultsEl } = setup();
  results.render({ mode: "review", learned: 0, remembered: 50, streak: 0 });
  assert.deepStrictEqual(tilesOf(resultsEl.innerHTML), ["review"]);
});

// ---------- the review part, kept in the tab between the two sessions ----------
function storage(values = {}) {
  return { values, getItem: (k) => (k in values ? values[k] : null), setItem(k, v) { values[k] = String(v); }, removeItem(k) { delete values[k]; } };
}
const RECAP = { reviewed: 12, remembered: 92 };

test("a saved recap is taken once", () => {
  const { SessionResults } = setup();
  const tab = storage();
  SessionResults.saveRecap(tab, RECAP);
  const { at, ...taken } = SessionResults.takeRecap(tab);
  assert.strictEqual(JSON.stringify(taken), JSON.stringify(RECAP));
  assert.ok(Date.now() - at < 1000);
  assert.strictEqual(SessionResults.takeRecap(tab), null);
});

test("an hours-old or broken recap is dropped, and no storage never throws", () => {
  const { SessionResults } = setup();
  const old = storage({ "jl-review-recap": JSON.stringify({ ...RECAP, at: Date.now() - 4 * 3600 * 1000 }) });
  assert.strictEqual(SessionResults.takeRecap(old), null);
  assert.strictEqual(old.values["jl-review-recap"], undefined);
  assert.strictEqual(SessionResults.takeRecap(storage({ "jl-review-recap": "{nope" })), null);
  assert.strictEqual(SessionResults.takeRecap(null), null);
  SessionResults.saveRecap(null, RECAP);
  SessionResults.saveRecap({ setItem() { throw new Error("full"); } }, RECAP);
});
