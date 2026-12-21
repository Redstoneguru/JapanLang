// The results at the end of a study session (not the free trial's, which has its own).
// Kept short on purpose: a few stat tiles and the button home, nothing to read.
//  - Review: % remembered first try; New: new cards learned; both, when reviews ran
//    straight on into new cards (the review part waits in the tab: saveRecap / takeRecap);
//  - the streak, from the server when the session ends.
window.SessionResults = (function () {
  const RECAP_KEY = "jl-review-recap";
  const RECAP_MAX_AGE_MS = 3 * 60 * 60 * 1000; // an old recap from an abandoned sitting is dropped
  const esc = (s) => window.escapeHtml(s);

  function tile(kind, big, label, count) {
    const data = count === undefined ? "" : ` data-count="${count}"`;
    return `<div class="${kind}"><b${data}>${esc(big)}</b><span>${esc(label)}</span></div>`;
  }

  // r: { mode, learned (count), remembered (0–100), streak?, review?: { remembered } }
  function tiles(r) {
    const review = r.review || (r.mode !== "new" ? r : null);
    const out = [];
    if (review) out.push(tile("is-review", `${review.remembered}%`, "remembered", review.remembered));
    if (r.mode === "new") out.push(tile("is-new", r.learned, r.learned === 1 ? "new card" : "new cards"));
    if (r.streak) out.push(tile("is-streak", `🔥 ${r.streak}`, "day streak"));
    return `<div class="done-stats">${out.join("")}</div>`;
  }

  // Counts the percentage up from 0, unless the device asks for less motion.
  function countUp(el) {
    const calm = !window.requestAnimationFrame || (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    if (!el || calm) return;
    const target = Number(el.dataset.count), start = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - start) / 700);
      el.textContent = `${Math.round(target * (1 - (1 - t) ** 3))}%`;
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  class SessionResults {
    constructor({ resultsEl, headlineEl }) {
      Object.assign(this, { resultsEl, headlineEl });
    }

    render(r) {
      this.headlineEl.hidden = true; // the tiles say it
      this.resultsEl.innerHTML = tiles(r);
      this.resultsEl.hidden = false;
      countUp(this.resultsEl.querySelector("[data-count]"));
    }
  }

  // The review part's results, kept in the tab while the New session runs. Never throws.
  SessionResults.saveRecap = (storage, recap) => {
    try { if (storage) storage.setItem(RECAP_KEY, JSON.stringify({ ...recap, at: Date.now() })); } catch (e) {}
  };

  // Reads and clears it: null if there's none, it's unreadable, or it's hours old.
  SessionResults.takeRecap = (storage) => {
    try {
      const raw = storage && storage.getItem(RECAP_KEY);
      if (!raw) return null;
      storage.removeItem(RECAP_KEY);
      const recap = JSON.parse(raw);
      return Date.now() - recap.at < RECAP_MAX_AGE_MS ? recap : null;
    } catch (e) { return null; }
  };

  return SessionResults;
})();
