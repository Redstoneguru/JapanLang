// New sessions only (study.js makes one when mode is "new"; Review and Practice don't have it).
// A new card keeps coming back until it gets "Got it" twice in a row, so this shows it:
//  - two dots on the card for its "Got it"s in a row so far (each card's `progress`, 0–2,
//    from the server or the free trial's source: flashcards/learning_progress.py);
//  - the counter as cards learned ("3 of 10 learned"), which only ever goes up;
//  - the first time a card comes back, a short line saying why (a few sessions, until closed).
window.NewCardProgress = (function () {
  const GOAL = 2;
  const TIP_KEY = "jl-learn-tip"; // sessions the tip has shown in, or "off" once closed
  const TIP_SESSIONS = 3;

  function dots(progress) {
    return [0, 1].map((i) => `<i${i < progress ? ' class="on"' : ""}></i>`).join("");
  }

  class NewCardProgress {
    constructor({ tipEl, storage }) {
      Object.assign(this, { tipEl, storage, progress: new Map(), seen: new Set(), tipShown: false });
      const close = tipEl && tipEl.querySelector("[data-close-tip]");
      if (close) close.addEventListener("click", () => this.closeTip());
    }

    start(cards) {
      cards.forEach((c) => this.progress.set(c.id, Math.min(c.progress || 0, GOAL)));
    }

    // After an answer is saved: the card's new progress, as the server or trial counted it.
    answered(card, reply) {
      if (reply && typeof reply.progress === "number") this.progress.set(card.id, reply.progress);
    }

    learned() {
      return [...this.progress.values()].filter((p) => p >= GOAL).length;
    }

    counterText() {
      return `${this.learned()} of ${this.progress.size} learned`;
    }

    // Share of the way through, counting each "Got it" in a row, so the bar moves on every one.
    barShare() {
      const steps = [...this.progress.values()].reduce((sum, p) => sum + Math.min(p, GOAL), 0);
      return this.progress.size ? steps / (GOAL * this.progress.size) : 0;
    }

    label(card, progress) {
      if (progress >= 1) return "1 more to go";
      return this.seen.has(card.id) ? "Try again" : "New";
    }

    badgeHtml(card) {
      const p = this.progress.get(card.id) || 0;
      const title = `${p} of ${GOAL} “Got it”s in a row`;
      return `<span class="learn-badge" title="${title}" aria-label="${title}">` +
        `<span class="learn-dots" aria-hidden="true">${dots(p)}</span>${this.label(card, p)}</span>`;
    }

    // Call when a card is put on screen, after badgeHtml (which needs to know if it's back).
    shown(card) {
      const back = this.seen.has(card.id);
      this.seen.add(card.id);
      this.showTip(back && !this.tipShown && this.tipWanted());
    }

    tipWanted() {
      const v = this.storage.getItem(TIP_KEY);
      return v !== "off" && Number(v || 0) < TIP_SESSIONS;
    }

    showTip(show) {
      if (!this.tipEl) return;
      this.tipEl.hidden = !show;
      if (!show) return;
      this.tipShown = true;
      this.storage.setItem(TIP_KEY, String(Number(this.storage.getItem(TIP_KEY) || 0) + 1));
    }

    closeTip() {
      this.storage.setItem(TIP_KEY, "off");
      if (this.tipEl) this.tipEl.hidden = true;
    }
  }

  NewCardProgress.GOAL = GOAL;
  return NewCardProgress;
})();
