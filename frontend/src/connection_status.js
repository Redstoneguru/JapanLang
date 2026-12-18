// The "Live / Saving… / Offline" label above a shared document.
//
// Short drops are hidden: the label only changes to "Reconnecting…" or
// "Offline" if the connection is still down after GRACE_MS.
// Workaround: Apache on the server closes the live connection after about
// 10 quiet seconds and the editor reconnects straight away, which made the
// label flash red every 10 seconds. The real fix is the Apache timeout
// (see planning.md, "Live docs reconnect every 10 seconds").

export const GRACE_MS = 4000;
export const SAVED_AFTER_MS = 1800;

// y-websocket status -> [label state, label text]
const DROP_LABELS = {
  connecting: ["connecting", "Reconnecting…"],
  disconnected: ["offline", "Offline – changes will sync when you reconnect"],
};

export class ConnectionStatus {
  // The default clock wraps the timer functions: called as clock.set(...) they'd get the clock
  // as `this`, which browsers refuse ("Illegal invocation").
  constructor(el, clock = { set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id) }) {
    this.el = el;
    this.clock = clock;
    this.timer = null;
    this.dropStatus = null;
    this.dropShown = false;
    this.show("connecting", "Connecting…");
  }

  // Called with y-websocket's "status" event: connected, connecting or disconnected.
  update(status) {
    if (status === "connected") this.connected();
    else this.dropped(status);
  }

  connected() {
    const hidingDrop = this.dropStatus !== null && this.el.dataset.state === "connected";
    this.cancel();
    if (!hidingDrop) this.show("connected", "Live");
  }

  dropped(status) {
    const pending = this.dropStatus !== null;
    this.dropStatus = status;
    if (this.dropShown) this.showDrop();
    else if (!pending) this.later(GRACE_MS, () => this.showDrop());
  }

  showDrop() {
    const [state, text] = DROP_LABELS[this.dropStatus] || DROP_LABELS.disconnected;
    this.dropShown = true;
    this.show(state, text);
  }

  synced() {
    this.cancel();
    this.show("connected", "Live · saved");
  }

  saving() {
    this.cancel();
    this.show("saving", "Saving…");
    this.later(SAVED_AFTER_MS, () => this.show("connected", "Live · saved"));
  }

  show(state, text) {
    this.el.dataset.state = state;
    this.el.textContent = text;
  }

  later(ms, fn) {
    this.timer = this.clock.set(fn, ms);
  }

  cancel() {
    if (this.timer !== null) this.clock.clear(this.timer);
    this.timer = null;
    this.dropStatus = null;
    this.dropShown = false;
  }
}
