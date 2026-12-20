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

const { showStep, setLine } = require("../trial_page.js");

function stepDialog() {
  return { dataset: {}, scrollTop: 200 };
}

test("the choice step is marked on the pop-up and starts at the top", () => {
  const dialog = stepDialog();
  showStep(dialog, "choice");
  assert.strictEqual(dialog.dataset.step, "choice");
  assert.strictEqual(dialog.scrollTop, 0);
});

test("the form step clears the mark, so it matches the pop-up without scripts", () => {
  const dialog = stepDialog();
  showStep(dialog, "choice");
  showStep(dialog, "form");
  assert.strictEqual("step" in dialog.dataset, false);
});

test("the set line says which set of how many", () => {
  assert.strictEqual(setLine({ set: 1, of: 4 }), "Set 1 of 4 · Save any time");
});
