// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { pendingNextStep } = require("../trial_pending.js");

test("a confirmed trial shows the booked page", () => {
  assert.strictEqual(pendingNextStep("scheduled"), "booked");
});

test("a trial still waiting keeps waiting", () => {
  assert.strictEqual(pendingNextStep("pending"), "wait");
});

test("a cancelled trial reloads the page", () => {
  assert.strictEqual(pendingNextStep("cancelled"), "reload");
});
