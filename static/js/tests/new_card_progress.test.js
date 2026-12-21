// Run with: node --test static/js/tests/*.test.js
// New sessions' dots, learned counter and "why is it back" tip (new_card_progress.js).
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript, fakeStorage } = require("./fake_dom.js");

function setup(storageValues = {}) {
  const doc = new FakeDocument();
  const close = doc.create("button", { dataset: { closeTip: "" } });
  const tip = doc.create("p", { id: "learn-tip", hidden: true }, [close]);
  const ctx = browserContext(doc);
  runScript(ctx, "new_card_progress.js");
  const storage = fakeStorage(storageValues);
  const progress = new ctx.NewCardProgress({ tipEl: tip, storage });
  return { progress, tip, close, storage };
}

const CARDS = [{ id: 1 }, { id: 2, progress: 1 }, { id: 3 }];
const show = (p, card) => { const html = p.badgeHtml(card); p.shown(card); return html; };

test("the counter counts cards learned out of the session's cards", () => {
  const { progress } = setup();
  progress.start(CARDS);
  assert.strictEqual(progress.counterText(), "0 of 3 learned");
  progress.answered(CARDS[1], { progress: 2 });
  assert.strictEqual(progress.counterText(), "1 of 3 learned");
});

test("the bar moves with every Got it in a row, and back with a Forgot", () => {
  const { progress } = setup();
  progress.start(CARDS);
  assert.strictEqual(progress.barShare(), 1 / 6);
  progress.answered(CARDS[0], { progress: 1 });
  assert.strictEqual(progress.barShare(), 2 / 6);
  progress.answered(CARDS[0], { progress: 0 });
  assert.strictEqual(progress.barShare(), 1 / 6);
});

test("a reply without progress (a failed save) changes nothing", () => {
  const { progress } = setup();
  progress.start(CARDS);
  progress.answered(CARDS[0], undefined);
  progress.answered(CARDS[0], {});
  assert.strictEqual(progress.barShare(), 1 / 6);
});

test("the badge: New with empty dots, then 1 more to go, or Try again after a Forgot", () => {
  const { progress } = setup();
  progress.start(CARDS);
  const first = show(progress, CARDS[0]);
  assert.match(first, />New</);
  assert.strictEqual((first.match(/class="on"/g) || []).length, 0);
  progress.answered(CARDS[0], { progress: 1 });
  const back = show(progress, CARDS[0]);
  assert.match(back, /1 more to go/);
  assert.strictEqual((back.match(/class="on"/g) || []).length, 1);
  progress.answered(CARDS[0], { progress: 0 });
  assert.match(show(progress, CARDS[0]), /Try again/);
});

test("a card half learned earlier starts with one dot filled", () => {
  const { progress } = setup();
  progress.start(CARDS);
  assert.match(show(progress, CARDS[1]), /1 more to go/);
});

test("the tip shows the first time a card comes back, then not again this session", () => {
  const { progress, tip, storage } = setup();
  progress.start(CARDS);
  show(progress, CARDS[0]);
  assert.strictEqual(tip.hidden, true);
  show(progress, CARDS[0]);
  assert.strictEqual(tip.hidden, false);
  assert.strictEqual(storage.values["jl-learn-tip"], "1");
  show(progress, CARDS[2]);
  show(progress, CARDS[2]);
  assert.strictEqual(tip.hidden, true);
});

test("the tip stops after three sessions", () => {
  const { progress, tip } = setup({ "jl-learn-tip": "3" });
  progress.start(CARDS);
  show(progress, CARDS[0]);
  show(progress, CARDS[0]);
  assert.strictEqual(tip.hidden, true);
});

test("closing the tip hides it for good", () => {
  const { progress, tip, close, storage } = setup();
  progress.start(CARDS);
  show(progress, CARDS[0]);
  show(progress, CARDS[0]);
  close.click();
  assert.strictEqual(tip.hidden, true);
  assert.strictEqual(storage.values["jl-learn-tip"], "off");
  const again = setup({ "jl-learn-tip": "off" });
  again.progress.start(CARDS);
  show(again.progress, CARDS[0]);
  show(again.progress, CARDS[0]);
  assert.strictEqual(again.tip.hidden, true);
});
