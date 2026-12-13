// Run with: node --test accounts/tests/js/*.test.js  (also run by accounts/tests/test_trial_rule_js.py)
const test = require("node:test");
const assert = require("node:assert");
const W = require("../../../static/js/slot_weeks.js");

const at = (y, m, d, h = 0, min = 0) => new Date(y, m - 1, d, h, min);

test("a week starts on Monday, even from a Sunday", () => {
  assert.deepStrictEqual(W.weekStart(at(2026, 12, 16, 15)), at(2026, 12, 14));
  assert.deepStrictEqual(W.weekStart(at(2026, 12, 20, 23)), at(2026, 12, 14));
  assert.deepStrictEqual(W.weekStart(at(2026, 12, 14)), at(2026, 12, 14));
});

test("adding days keeps the time of day across months", () => {
  assert.deepStrictEqual(W.addDays(at(2026, 12, 30, 9), 3), at(2027, 1, 2, 9));
});

test("only weeks with free times are listed, in order, without repeats", () => {
  const slots = [at(2027, 1, 6, 10), at(2026, 12, 16, 10), at(2026, 12, 17, 18)];
  assert.deepStrictEqual(W.weeksWithSlots(slots), [at(2026, 12, 14), at(2027, 1, 4)]);
});

test("no free times means no weeks", () => {
  assert.deepStrictEqual(W.weeksWithSlots([]), []);
});

test("a week has 7 days, each with its own times in order", () => {
  const slots = [at(2026, 12, 16, 11), at(2026, 12, 16, 10), at(2026, 12, 19, 9), at(2026, 12, 21, 9)];
  const days = W.weekDays(at(2026, 12, 14), slots);
  assert.strictEqual(days.length, 7);
  assert.deepStrictEqual(days[2].slots, [at(2026, 12, 16, 10), at(2026, 12, 16, 11)]);
  assert.deepStrictEqual(days[5].slots, [at(2026, 12, 19, 9)]);
  assert.deepStrictEqual(days[0].slots, []);
  assert.ok(days.every((d) => !d.slots.some((s) => s >= at(2026, 12, 21))));
});

test("same day ignores the time", () => {
  assert.ok(W.sameDay(at(2026, 12, 16, 1), at(2026, 12, 16, 23)));
  assert.ok(!W.sameDay(at(2026, 12, 16, 23), at(2026, 12, 17, 0)));
});
