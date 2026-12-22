// Run with: node --test static/js/tests/*.test.js
// The home page's demo cards (demo_cards.js): tap to flip; the first flip shows the way on.
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript } = require("./fake_dom.js");

function setup({ withNext = true } = {}) {
  const doc = new FakeDocument();
  const cards = [0, 1].map(() => doc.create("button", { classes: new Set(["demo-card"]) }));
  cards.forEach((card) => doc.body.appendChild(card));
  doc.querySelectorAll = (sel) => doc.body.querySelectorAll(sel); // the fake document has no own search
  const next = withNext ? doc.create("p", { id: "demo-next", classes: new Set(["demo-next", "is-waiting"]) }) : null;
  if (next) next.setAttribute("aria-hidden", "true");
  runScript(browserContext(doc), "demo_cards.js");
  return { cards, next };
}

test("tapping a card flips it", () => {
  const { cards } = setup();
  cards[0].click();
  assert.ok(cards[0].classList.contains("is-flipped"));
  assert.ok(!cards[1].classList.contains("is-flipped"));
});

test("the way on to real cards waits in its kept space until a card is flipped", () => {
  const { cards, next } = setup();
  assert.ok(next.classList.contains("is-waiting"));
  cards[1].click();
  assert.ok(!next.classList.contains("is-waiting"));
  assert.strictEqual(next.getAttribute("aria-hidden"), null);
});

test("a page without the way on still flips cards", () => {
  const { cards } = setup({ withNext: false });
  cards[0].click();
  assert.ok(cards[0].classList.contains("is-flipped"));
});
