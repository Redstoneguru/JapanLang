// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");

globalThis.window = globalThis.window || { slotWeeks: {} };

test("a time button's spoken label includes the day", async () => {
  const { slotLabel } = await import("../slot_picker.js");
  const label = slotLabel(new Date(2027, 2, 4, 11, 0));
  assert.match(label, /Thursday/);
  assert.match(label, /4/);
  assert.match(label, /11:00/);
});
