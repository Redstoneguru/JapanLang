// Run with: node --test static/js/tests/*.test.js
// Swiping a flipped flashcard (card_swipe.js) on a fake DOM, with timers the test runs by hand.
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript } = require("./fake_dom.js");

function setup({ allowed = true } = {}) {
  const doc = new FakeDocument();
  const card = doc.create("div", { id: "card", offsetWidth: 300 });
  const tint = doc.create("div", { id: "swipe-tint" });
  const timers = [];
  const ctx = browserContext(doc, { setTimeout: (fn) => timers.push(fn) });
  runScript(ctx, "card_swipe.js");
  const swipes = [];
  const token = { card: 1 };
  new ctx.CardSwipe(card, tint, { canSwipe: () => (allowed ? token : null), onSwipe: (dir, t) => swipes.push([dir, t]) });
  const runTimers = () => { while (timers.length) timers.shift()(); };
  return { card, tint, swipes, token, timers, runTimers, CardSwipe: ctx.CardSwipe };
}

// A press at x=100, moves to each x (y moves by dy), then lets go after `ms`.
function drag(card, xs, { dy = 0, ms = 400 } = {}) {
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  xs.forEach((x) => card.dispatch("pointermove", { clientX: x, clientY: 100 + dy, timeStamp: ms / 2 }));
  card.dispatch("pointerup", { clientX: xs[xs.length - 1], clientY: 100 + dy, timeStamp: ms });
}

test("decide: far enough either way answers; short and slow springs back", () => {
  const { CardSwipe } = setup();
  assert.strictEqual(CardSwipe.decide(95, 300, 500), 1);
  assert.strictEqual(CardSwipe.decide(-95, 300, 500), -1);
  assert.strictEqual(CardSwipe.decide(60, 300, 500), 0);
});

test("decide: a quick flick counts even when short, a tiny twitch never does", () => {
  const { CardSwipe } = setup();
  assert.strictEqual(CardSwipe.decide(60, 300, 50), 1);
  assert.strictEqual(CardSwipe.decide(-20, 300, 5), 0);
});

test("strength grows with distance and stops at 1", () => {
  const { CardSwipe } = setup();
  assert.strictEqual(CardSwipe.strength(0, 300), 0);
  assert.strictEqual(CardSwipe.strength(45, 300), 0.5);
  assert.strictEqual(CardSwipe.strength(-500, 300), 1);
});

test("dragging right moves the card and turns the page green", () => {
  const { card, tint } = setup();
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  card.dispatch("pointermove", { clientX: 160, clientY: 102, timeStamp: 100 });
  assert.match(card.style.transform, /translateX\(60px\)/);
  assert.ok(tint.classList.contains("good") && !tint.classList.contains("again"));
  assert.ok(Number(tint.style.opacity) > 0 && !tint.classList.contains("ready"));
});

test("dragging left past the line turns the page a deeper red", () => {
  const { card, tint } = setup();
  card.dispatch("pointerdown", { clientX: 200, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  card.dispatch("pointermove", { clientX: 50, clientY: 100, timeStamp: 100 });
  assert.ok(tint.classList.contains("again") && tint.classList.contains("ready"));
  assert.strictEqual(tint.style.opacity, "1");
});

test("a long swipe right answers Got it after the card flies off, with the token it started with", () => {
  const { card, tint, swipes, token, runTimers } = setup();
  drag(card, [130, 250]);
  assert.strictEqual(swipes.length, 0);
  runTimers();
  assert.deepStrictEqual(swipes, [[1, token]]);
  assert.strictEqual(card.style.transform, "");
  assert.strictEqual(tint.style.opacity, "0");
});

test("a long swipe left answers Forgot", () => {
  const { card, swipes, runTimers } = setup();
  drag(card, [70, -50]);
  runTimers();
  assert.deepStrictEqual(swipes.map((s) => s[0]), [-1]);
});

test("a short slow drag springs back and answers nothing", () => {
  const { card, tint, swipes, timers } = setup();
  drag(card, [130, 150], { ms: 1000 });
  assert.strictEqual(timers.length, 0);
  assert.deepStrictEqual(swipes, []);
  assert.strictEqual(card.style.transform, "");
  assert.strictEqual(tint.style.opacity, "0");
});

test("a mostly vertical drag is left to scrolling", () => {
  const { card, swipes, timers } = setup();
  drag(card, [130, 250], { dy: 400 });
  assert.strictEqual(card.style.transform, undefined);
  assert.strictEqual(timers.length + swipes.length, 0);
});

test("nothing moves while swiping isn't allowed (an unflipped card)", () => {
  const { card, swipes, timers } = setup({ allowed: false });
  drag(card, [130, 250]);
  assert.strictEqual(card.style.transform, undefined);
  assert.strictEqual(timers.length + swipes.length, 0);
});

test("the click that ends a drag doesn't reach the card's tap handler, but a later tap does", () => {
  const { card } = setup();
  let taps = 0;
  card.addEventListener("click", () => { taps += 1; });
  drag(card, [130, 150], { ms: 1000 });
  card.click();
  assert.strictEqual(taps, 0);
  card.dispatch("pointerdown", { clientX: 100, clientY: 100, timeStamp: 0, pointerId: 1, button: 0 });
  card.click();
  assert.strictEqual(taps, 1);
});

test("a second swipe can't start while the first card is still flying off", () => {
  const { card, swipes, runTimers } = setup();
  drag(card, [130, 250]);
  drag(card, [130, 250]);
  runTimers();
  assert.strictEqual(swipes.length, 1);
});
