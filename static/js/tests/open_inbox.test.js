// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { phoneKind, appLink, onClick, IOS_GIVE_UP_MS } = require("../open_inbox.js");

const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148";
const IPAD = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.1 Safari/605.1.15";
const ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36";
const DATA = { ios: "googlegmail://", android: "intent://#Intent;package=com.google.android.gm;end" };
const WEB = "https://mail.google.com/mail/u/0/";

function fakeWin(userAgent, maxTouchPoints = 0) {
  const win = { navigator: { userAgent, maxTouchPoints }, assigned: [], opened: [], timers: [], listeners: {} };
  win.document = { hidden: false, addEventListener: (name, fn) => { win.listeners[name] = fn; } };
  win.location = { assign: (url) => win.assigned.push(url) };
  win.open = (url) => { win.opened.push(url); return {}; };
  win.setTimeout = (fn, ms) => win.timers.push({ fn, ms, live: true }) - 1;
  win.clearTimeout = (id) => { win.timers[id].live = false; };
  win.addEventListener = (name, fn) => { win.listeners[name] = fn; };
  return win;
}

function click(win) {
  const event = { prevented: false, preventDefault() { this.prevented = true; } };
  onClick(win, { href: WEB, dataset: DATA }, event);
  return event;
}

function runTimer(win) {
  const t = win.timers[0];
  if (t.live) t.fn();
}

test("phones are told apart from computers", () => {
  assert.strictEqual(phoneKind(IPHONE, 5), "ios");
  assert.strictEqual(phoneKind(IPAD, 5), "ios");
  assert.strictEqual(phoneKind(ANDROID, 5), "android");
  assert.strictEqual(phoneKind(IPAD, 0), null); // a real Mac
});

test("each phone gets its own app link, a computer none", () => {
  assert.strictEqual(appLink("ios", DATA), "googlegmail://");
  assert.strictEqual(appLink("android", DATA), DATA.android);
  assert.strictEqual(appLink(null, DATA), null);
  assert.strictEqual(appLink("android", { ios: "message://" }), null);
});

test("a computer just follows the webmail link", () => {
  const win = fakeWin(IPAD, 0);
  assert.strictEqual(click(win).prevented, false);
  assert.deepStrictEqual(win.assigned, []);
});

test("Android opens the app through the intent", () => {
  const win = fakeWin(ANDROID, 5);
  assert.strictEqual(click(win).prevented, true);
  assert.deepStrictEqual(win.assigned, [DATA.android]);
});

test("iPhone opens the app and does nothing more once it's open", () => {
  const win = fakeWin(IPHONE, 5);
  click(win);
  assert.deepStrictEqual(win.assigned, ["googlegmail://"]);
  win.document.hidden = true;
  win.listeners.visibilitychange();
  runTimer(win);
  assert.deepStrictEqual(win.opened, []);
});

test("iPhone without the app opens the webmail after a moment", () => {
  const win = fakeWin(IPHONE, 5);
  click(win);
  assert.strictEqual(win.timers[0].ms, IOS_GIVE_UP_MS);
  runTimer(win);
  assert.deepStrictEqual(win.opened, [WEB]);
});

test("if the browser blocks the new tab, the webmail opens in this one", () => {
  const win = fakeWin(IPHONE, 5);
  win.open = () => null;
  click(win);
  runTimer(win);
  assert.deepStrictEqual(win.assigned, ["googlegmail://", WEB]);
});
