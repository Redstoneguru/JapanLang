// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { bindPref } = require("../study_prefs.js");

function fakeStorage(values = {}) {
  return { values, getItem: (k) => (k in values ? values[k] : null), setItem(k, v) { values[k] = v; } };
}

function fakeBox(defaultChecked) {
  const box = { defaultChecked, checked: defaultChecked, listeners: [] };
  box.addEventListener = (event, fn) => box.listeners.push(fn);
  box.click = () => { box.checked = !box.checked; box.listeners.forEach((fn) => fn()); };
  return box;
}

test("the free trial's tick is saved, so the first real session keeps it", () => {
  const storage = fakeStorage();
  bindPref(fakeBox(true), "jl-auto-reading", () => {}, storage);  // the trial page
  const later = fakeBox(false);  // the study page after sign-up
  bindPref(later, "jl-auto-reading", () => {}, storage);
  assert.strictEqual(later.checked, true);
});

test("an unticked default saves nothing", () => {
  const storage = fakeStorage();
  bindPref(fakeBox(false), "jl-auto-reading", () => {}, storage);
  assert.deepStrictEqual(storage.values, {});
});

test("a saved choice wins over the page's default", () => {
  const box = fakeBox(true);
  bindPref(box, "jl-auto-reading", () => {}, fakeStorage({ "jl-auto-reading": "0" }));
  assert.strictEqual(box.checked, false);
});

test("changing the box saves it and tells the page", () => {
  const storage = fakeStorage();
  let told = 0;
  const box = fakeBox(false);
  bindPref(box, "jl-auto-reading", () => { told += 1; }, storage);
  box.click();
  assert.strictEqual(storage.values["jl-auto-reading"], "1");
  assert.strictEqual(told, 1);
});

test("storage that throws leaves the page's default and still works", () => {
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  const box = fakeBox(true);
  let told = 0;
  bindPref(box, "jl-auto-reading", () => { told += 1; }, broken);
  box.click();
  assert.strictEqual(box.checked, false);
  assert.strictEqual(told, 1);
});
