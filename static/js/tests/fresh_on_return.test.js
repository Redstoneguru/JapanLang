// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { freshen, wire } = require("../fresh_on_return.js");

function fakeDoc() {
  const form = { resets: 0, reset() { this.resets += 1; } };
  return { form, querySelectorAll: (sel) => (sel === "form[data-fresh-on-return]" ? [form] : []) };
}

function fakeWindow() {
  const listeners = {};
  return { document: fakeDoc(), listeners, addEventListener: (name, fn) => { listeners[name] = fn; } };
}

test("freshen puts each marked form back to what the server sent", () => {
  const doc = fakeDoc();
  freshen(doc);
  assert.strictEqual(doc.form.resets, 1);
});

test("coming back from the back/forward cache freshens the form", () => {
  const win = fakeWindow();
  wire(win);
  win.listeners.pageshow({ persisted: true });
  assert.strictEqual(win.document.form.resets, 1);
});

test("a normal page load leaves the form alone", () => {
  const win = fakeWindow();
  wire(win);
  win.listeners.pageshow({ persisted: false });
  assert.strictEqual(win.document.form.resets, 0);
});
