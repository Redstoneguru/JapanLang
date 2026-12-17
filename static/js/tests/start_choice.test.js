// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { pauseFor, choose, reset, PAUSE_MS } = require("../start_choice.js");

function classes() {
  const set = new Set();
  return { set, add: (c) => set.add(c), remove: (c) => set.delete(c), contains: (c) => set.has(c) };
}

function fakeButton(value) {
  return { name: "start", value, disabled: false, classList: classes() };
}

function fakeForm(buttons) {
  const form = { buttons, added: [], submitted: 0, classList: classes(),
                 appendChild(el) { el.remove = () => { form.added = form.added.filter((a) => a !== el); };
                                   form.added.push(el); },
                 submit() { form.submitted += 1; } };
  form.querySelectorAll = (selector) => ({
    "button": buttons,
    ".is-chosen": buttons.filter((b) => b.classList.contains("is-chosen")),
    "[data-start-answer]": [...form.added],
  })[selector];
  return form;
}

function fakeEnv(reducedMotion = false) {
  const timers = [];
  return { timers, reducedMotion, document: { createElement: () => ({ setAttribute(k) { this[k] = true; } }) },
           setTimeout: (fn, ms) => timers.push({ fn, ms }) };
}

function setUp(reducedMotion) {
  const chosen = fakeButton("new");
  const other = fakeButton("kana");
  const form = fakeForm([chosen, other]);
  const env = fakeEnv(reducedMotion);
  choose(form, chosen, env);
  return { chosen, other, form, env };
}

test("only the tapped tile shows as selected", () => {
  const { chosen, other, form } = setUp();
  assert.ok(chosen.classList.contains("is-chosen") && form.classList.contains("has-choice"));
  assert.ok(!other.classList.contains("is-chosen"));
});

test("the answer is still sent once the buttons are disabled", () => {
  const { chosen, other, form } = setUp();
  assert.ok(chosen.disabled && other.disabled);
  assert.deepStrictEqual([form.added[0].name, form.added[0].value], ["start", "new"]);
});

test("the form goes after a short pause, so the selection is seen", () => {
  const { form, env } = setUp();
  assert.strictEqual(form.submitted, 0);
  assert.strictEqual(env.timers[0].ms, PAUSE_MS);
  env.timers[0].fn();
  assert.strictEqual(form.submitted, 1);
});

test("with reduced motion there is no pause", () => {
  assert.strictEqual(pauseFor(true), 0);
  assert.strictEqual(setUp(true).env.timers[0].ms, 0);
});

test("coming back to the page makes it fresh again", () => {
  const { chosen, other, form } = setUp();
  reset(form);
  assert.ok(!chosen.classList.contains("is-chosen") && !form.classList.contains("has-choice"));
  assert.ok(!chosen.disabled && !other.disabled);
  assert.deepStrictEqual(form.added, []);
});

test("after a reset a new tap works", () => {
  const { other, form, env } = setUp();
  reset(form);
  choose(form, other, env);
  assert.ok(other.classList.contains("is-chosen"));
  assert.deepStrictEqual(form.added.map((a) => a.value), ["kana"]);
});
