// The "confirm your email" page: checks every few seconds whether the trial has been
// confirmed (in this browser or on another device) and then shows "You're booked!".

// What the page should do for a trial status from /book/<token>/status/.
function pendingNextStep(status) {
  if (status === "scheduled") return "booked";
  return status === "pending" ? "wait" : "reload"; // cancelled: show the page as it is now
}

if (typeof module !== "undefined") module.exports = { pendingNextStep };

(function () {
  if (typeof document === "undefined") return;
  const el = document.querySelector("[data-trial-status]");
  if (!el) return;
  const EVERY = 5000;
  const GIVE_UP_AFTER = 2 * 60 * 60 * 1000; // a tab left open all day shouldn't keep asking
  const started = Date.now();
  const act = { booked: () => window.location.assign(el.dataset.bookedUrl), reload: () => window.location.reload(), wait() {} };

  async function check() {
    if (document.hidden || Date.now() - started > GIVE_UP_AFTER) return;
    try {
      const res = await fetch(el.dataset.trialStatus, { headers: { Accept: "application/json" } });
      if (res.status === 404) return act.reload(); // cancelled, or moved to a new email: this link is gone
      if (res.ok) act[pendingNextStep((await res.json()).status)]();
    } catch (e) { /* offline for a moment: try again next time */ }
  }

  setInterval(check, EVERY);
  document.addEventListener("visibilitychange", check);
})();
