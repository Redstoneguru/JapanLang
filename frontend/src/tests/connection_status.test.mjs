// Run with: node --test frontend/src/tests/*.test.mjs  (also run by documents/tests/test_editor_js.py)
import test from "node:test";
import assert from "node:assert";
import { ConnectionStatus, GRACE_MS, SAVED_AFTER_MS } from "../connection_status.js";

// A clock we move by hand instead of waiting for real timers.
class FakeClock {
  constructor() {
    this.now = 0;
    this.timers = new Map();
    this.nextId = 1;
  }
  set = (fn, ms) => {
    this.timers.set(this.nextId, { fn, at: this.now + ms });
    return this.nextId++;
  };
  clear = (id) => this.timers.delete(id);
  tick(ms) {
    this.now += ms;
    for (const [id, t] of [...this.timers]) {
      if (t.at <= this.now) this.timers.delete(id) && t.fn();
    }
  }
}

const setup = () => {
  const el = { dataset: {}, textContent: "" };
  const clock = new FakeClock();
  return { el, clock, status: new ConnectionStatus(el, clock) };
};

const live = () => {
  const s = setup();
  s.status.update("connected");
  s.status.synced();
  return s;
};

test("starts as Connecting…", () => {
  const { el } = setup();
  assert.strictEqual(el.dataset.state, "connecting");
  assert.strictEqual(el.textContent, "Connecting…");
});

test("first connection shows Live, then Live · saved once synced", () => {
  const { el, status } = setup();
  status.update("connected");
  assert.strictEqual(el.textContent, "Live");
  status.synced();
  assert.strictEqual(el.textContent, "Live · saved");
});

test("a quick drop and reconnect never changes the label", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  status.update("connecting");
  clock.tick(300);
  status.update("connected");
  clock.tick(GRACE_MS * 2);
  assert.strictEqual(el.dataset.state, "connected");
  assert.strictEqual(el.textContent, "Live · saved");
});

test("a drop longer than the grace period shows Reconnecting…", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  status.update("connecting");
  clock.tick(GRACE_MS);
  assert.strictEqual(el.dataset.state, "connecting");
  assert.strictEqual(el.textContent, "Reconnecting…");
});

test("a long drop shows Offline while disconnected", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  clock.tick(GRACE_MS);
  assert.strictEqual(el.dataset.state, "offline");
  assert.match(el.textContent, /^Offline/);
});

test("once a drop is showing, the label follows each status change", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  clock.tick(GRACE_MS);
  status.update("connecting");
  assert.strictEqual(el.textContent, "Reconnecting…");
  status.update("disconnected");
  assert.strictEqual(el.dataset.state, "offline");
});

test("reconnecting after a shown drop goes back to Live", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  clock.tick(GRACE_MS);
  status.update("connected");
  assert.strictEqual(el.textContent, "Live");
  clock.tick(GRACE_MS);
  assert.strictEqual(el.textContent, "Live");
});

test("a drop is still caught if a reconnect attempt fails", () => {
  const { el, clock, status } = live();
  status.update("disconnected");
  clock.tick(GRACE_MS - 1);
  status.update("connecting");
  status.update("disconnected");
  clock.tick(1);
  assert.strictEqual(el.dataset.state, "offline");
});

test("saving shows Saving…, then Live · saved", () => {
  const { el, clock, status } = live();
  status.saving();
  assert.strictEqual(el.textContent, "Saving…");
  clock.tick(SAVED_AFTER_MS);
  assert.strictEqual(el.textContent, "Live · saved");
});

test("a drop during Saving… doesn't later get overwritten by Live · saved", () => {
  const { el, clock, status } = live();
  status.saving();
  status.update("disconnected");
  clock.tick(GRACE_MS + SAVED_AFTER_MS);
  assert.strictEqual(el.dataset.state, "offline");
});

test("a quick drop during Saving… comes back as Live", () => {
  const { el, clock, status } = live();
  status.saving();
  status.update("disconnected");
  clock.tick(200);
  status.update("connected");
  assert.strictEqual(el.textContent, "Live");
});

// Browsers throw "Illegal invocation" when setTimeout is called with some other object as `this`
// (as clock.set(...) would); node doesn't, so this stands in a strict one.
test("the default clock calls the timer functions plainly, as browsers require", () => {
  const real = { set: globalThis.setTimeout, clear: globalThis.clearTimeout };
  const calls = [];
  globalThis.setTimeout = function (fn, ms) {
    if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
    calls.push(ms);
    return 7;
  };
  globalThis.clearTimeout = function () {
    if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
  };
  try {
    const status = new ConnectionStatus({ dataset: {}, textContent: "" });
    status.saving();
    status.synced();
    assert.deepStrictEqual(calls, [SAVED_AFTER_MS]);
  } finally {
    globalThis.setTimeout = real.set;
    globalThis.clearTimeout = real.clear;
  }
});
