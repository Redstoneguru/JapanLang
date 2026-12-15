// window.withRetry(fn): runs fn() (which returns a promise) and tries again after 1, 3 and 9
// seconds when the connection fails or the server has a hiccup (no status, or 5xx). While it
// keeps failing, a banner says answers will be saved when the connection is back.
window.withRetry = (function () {
  const WAITS = [1000, 3000, 9000];
  let troubled = 0;
  const banner = () => document.getElementById("connection-banner") || makeBanner();

  function makeBanner() {
    const el = document.createElement("div");
    el.id = "connection-banner";
    el.className = "connection-banner";
    el.setAttribute("role", "status");
    el.hidden = true;
    el.textContent = "Connection trouble: your answers will be saved as soon as it's back. Keep this page open.";
    document.body.append(el);
    return el;
  }

  const retryable = (e) => !e.status || e.status >= 500;
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const show = (delta) => { troubled += delta; banner().hidden = troubled <= 0; };

  async function attempt(fn, n) {
    try {
      return await fn();
    } catch (e) {
      if (n >= WAITS.length || !retryable(e)) throw e;
      if (n === 0) show(1);
      try { await wait(WAITS[n]); return await attempt(fn, n + 1); } finally { if (n === 0) show(-1); }
    }
  }

  return (fn) => attempt(fn, 0);
})();
