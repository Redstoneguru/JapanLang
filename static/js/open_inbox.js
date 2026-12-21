// The "Open Gmail" button on the confirm-your-email page. A computer just follows the link to the
// webmail. A phone tries the mail app first: Android gets a Chrome intent (which falls back to the
// webmail by itself); iPhone gets the app's URL scheme, and the webmail if the app didn't open.

const IOS_GIVE_UP_MS = 1500; // the app didn't open by then: it isn't installed

// "ios", "android" or null (a computer). iPads report as a Mac but have a touch screen.
function phoneKind(userAgent, maxTouchPoints) {
  if (/android/i.test(userAgent)) return "android";
  if (/iphone|ipad|ipod/i.test(userAgent)) return "ios";
  return /macintosh/i.test(userAgent) && maxTouchPoints > 1 ? "ios" : null;
}

// The app link for this phone from the button's data-* attributes, or null to use the webmail.
function appLink(kind, dataset) {
  if (kind === "android") return dataset.android || null;
  return kind === "ios" ? dataset.ios || null : null;
}

// Opens the webmail in a new tab, or in this one if the browser blocks a tab not opened by a tap.
function openWeb(win, url) {
  if (!win.open(url, "_blank", "noopener")) win.location.assign(url);
}

// Tries the iPhone app; if the page is still on screen a moment later, opens the webmail instead.
function tryIosApp(win, scheme, webUrl) {
  const timer = win.setTimeout(() => { if (!win.document.hidden) openWeb(win, webUrl); }, IOS_GIVE_UP_MS);
  const cancel = () => { if (win.document.hidden) win.clearTimeout(timer); };
  win.document.addEventListener("visibilitychange", cancel, { once: true });
  win.addEventListener("pagehide", () => win.clearTimeout(timer), { once: true });
  win.location.assign(scheme);
}

function onClick(win, link, event) {
  const kind = phoneKind(win.navigator.userAgent, win.navigator.maxTouchPoints || 0);
  const app = appLink(kind, link.dataset);
  if (!app) return; // a computer, or no app for this service: follow the webmail link
  event.preventDefault();
  if (kind === "android") win.location.assign(app);
  else tryIosApp(win, app, link.href);
}

function wire(win) {
  const link = win.document.querySelector("[data-open-inbox]");
  if (link) link.addEventListener("click", (event) => onClick(win, link, event));
}

if (typeof module !== "undefined") module.exports = { phoneKind, appLink, tryIosApp, onClick, wire, IOS_GIVE_UP_MS };
if (typeof window !== "undefined" && typeof module === "undefined") wire(window);
