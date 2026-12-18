// Run with: node --test static/js/tests/*.test.js
// page_helpers.js: the behaviours that replaced inline onchange/onclick handlers (CSP).
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript } = require("./fake_dom.js");

function page() {
  const doc = new FakeDocument();
  runScript(browserContext(doc), "page_helpers.js");
  return doc;
}

const fire = (doc, type, target) => doc.dispatchEvent({ type, target });

test("a select marked data-submit-on-change sends its form", () => {
  const doc = page();
  const sent = [];
  const form = { requestSubmit: () => sent.push("requestSubmit") };
  fire(doc, "change", doc.create("select", { form, dataset: { submitOnChange: "" } }));
  assert.deepStrictEqual(sent, ["requestSubmit"]);
});

test("older browsers without requestSubmit fall back to submit", () => {
  const doc = page();
  const sent = [];
  fire(doc, "change", doc.create("select", { form: { submit: () => sent.push("submit") }, dataset: { submitOnChange: "" } }));
  assert.deepStrictEqual(sent, ["submit"]);
});

test("unmarked fields don't send anything", () => {
  const doc = page();
  const sent = [];
  fire(doc, "change", doc.create("select", { form: { requestSubmit: () => sent.push(1) } }));
  assert.deepStrictEqual(sent, []);
});

test("an input marked data-select-on-click selects its text", () => {
  const doc = page();
  let selected = 0;
  const input = doc.create("input", { dataset: { selectOnClick: "" }, select: () => selected++ });
  fire(doc, "click", input);
  fire(doc, "click", doc.create("input", { select: () => selected++ }));
  assert.strictEqual(selected, 1);
});
