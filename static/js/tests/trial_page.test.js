// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { openModal } = require("../trial_page.js");

function fakeDialog(open = false) {
  const calls = [];
  return {
    open,
    calls,
    showModal() { calls.push("showModal"); this.open = true; },
    focus() { calls.push("focus"); },
  };
}

test("opening the pop-up focuses the pop-up itself, not its close button", () => {
  const dialog = fakeDialog();
  openModal(dialog);
  assert.deepStrictEqual(dialog.calls, ["showModal", "focus"]);
});

test("an open pop-up is left alone", () => {
  const dialog = fakeDialog(true);
  openModal(dialog);
  assert.deepStrictEqual(dialog.calls, []);
});
