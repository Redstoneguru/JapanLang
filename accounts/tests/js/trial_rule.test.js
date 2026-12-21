// Run with: node --test accounts/tests/js/*.test.js  (also run by accounts/tests/test_trial_rule_js.py)
const test = require("node:test");
const assert = require("node:assert");
const rule = require("../../../static/js/trial_rule.js");

const FORGOT = 1, GOT_IT = 3;
const a = (card, rating) => ({ card, rating });

test("a card is learned after two Got its in a row", () => {
  assert.strictEqual(rule.isLearned([a(1, GOT_IT)], 1), false);
  assert.strictEqual(rule.isLearned([a(1, GOT_IT), a(1, GOT_IT)], 1), true);
});

test("Forgot starts the card over", () => {
  assert.strictEqual(rule.isLearned([a(1, GOT_IT), a(1, FORGOT), a(1, GOT_IT)], 1), false);
  assert.strictEqual(rule.streak([a(1, GOT_IT), a(1, FORGOT), a(1, GOT_IT)], 1), 1);
});

test("answers to other cards don't break a streak", () => {
  assert.strictEqual(rule.isLearned([a(1, GOT_IT), a(2, FORGOT), a(1, GOT_IT)], 1), true);
});

test("unfinished keeps unlearned cards in their order", () => {
  const cards = [{ id: 1 }, { id: 2 }, { id: 3 }];
  const answers = [a(2, GOT_IT), a(2, GOT_IT), a(3, GOT_IT)];
  assert.deepStrictEqual(rule.unfinished(cards, answers).map((c) => c.id), [1, 3]);
});

test("the summary counts each card once, by its first answer", () => {
  const answers = [a(1, GOT_IT), a(2, FORGOT), a(1, GOT_IT), a(2, GOT_IT), a(3, 2)];
  assert.deepStrictEqual(rule.summary(answers), { unique: 3, right: 2, forgot: 1, minutes: 1 });
});

test("the summary of no answers is empty", () => {
  assert.deepStrictEqual(rule.summary([]), { unique: 0, right: 0, forgot: 0, minutes: 1 });
});

test("the summary's minutes add up the time spent answering", () => {
  const timed = [{ card: 1, rating: GOT_IT, response_ms: 90000 }, { card: 1, rating: GOT_IT, response_ms: 60000 }];
  assert.strictEqual(rule.summary(timed).minutes, 3);
});

test("progress counts Got its in a row for the dots, stopping at 2", () => {
  assert.strictEqual(rule.progress([], 1), 0);
  assert.strictEqual(rule.progress([a(1, GOT_IT)], 1), 1);
  assert.strictEqual(rule.progress([a(1, GOT_IT), a(1, FORGOT)], 1), 0);
  assert.strictEqual(rule.progress([a(1, GOT_IT), a(1, GOT_IT), a(1, GOT_IT)], 1), 2);
});
