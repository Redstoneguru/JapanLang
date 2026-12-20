// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { bindMenu } = require("../nav_menu.js");

function fakeTarget(attrs = {}) {
  const listeners = {};
  const classes = new Set();
  return {
    classes,
    classList: { toggle: (n, force) => (force ? classes.add(n) : classes.delete(n)) },
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    setAttribute: (k, v) => { attrs[k] = v; },
    addEventListener: (event, fn) => { listeners[event] = fn; },
    fire: (event, detail = {}) => listeners[event](detail),
  };
}

function menu() {
  const button = fakeTarget({ "aria-expanded": "false" });
  const panel = fakeTarget();
  const doc = fakeTarget();
  bindMenu(button, panel, doc);
  return { button, panel, doc };
}

test("the button opens the menu and says so", () => {
  const { button, panel } = menu();
  button.fire("click");
  assert.strictEqual(button.getAttribute("aria-expanded"), "true");
  assert.ok(panel.classes.has("is-open"));
});

test("a second tap closes it", () => {
  const { button, panel } = menu();
  button.fire("click");
  button.fire("click");
  assert.strictEqual(button.getAttribute("aria-expanded"), "false");
  assert.ok(!panel.classes.has("is-open"));
});

test("Escape closes it, other keys don't", () => {
  const { button, panel, doc } = menu();
  button.fire("click");
  doc.fire("keydown", { key: "a" });
  assert.ok(panel.classes.has("is-open"));
  doc.fire("keydown", { key: "Escape" });
  assert.ok(!panel.classes.has("is-open"));
});
