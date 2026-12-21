// Swiping a flipped flashcard sideways answers it: right = Got it, left = Forgot (the same
// sides as the buttons and the → / ← keys). While it moves, the page behind turns green or
// red, deeper the further it goes. study.js says when a swipe is allowed and what it does:
//   new CardSwipe(cardEl, tintEl, { canSwipe: () => token or null, onSwipe: (dir, token) => {} })
// canSwipe's token (study.js: the card on screen) comes back with onSwipe, so an answer
// given another way during the fly-out animation isn't counted twice.
// onTap (optional) runs when a finger lifts from a tap, without waiting for the click: some phone
// browsers (Brave on Android) swallow the click after the first tap. A mouse still uses click.
window.CardSwipe = (function () {
  const COMMIT = 0.3; // share of the card's width that counts as an answer
  const FLICK = 0.6; // px per ms: a quick flick counts even when it's short
  const START = 10; // px before a press becomes a drag, so a tap is still a tap
  const FLY_MS = 180;

  // +1 (Got it), -1 (Forgot) or 0 (not far or fast enough: the card springs back)
  function decide(dx, width, ms) {
    const far = Math.abs(dx) >= width * COMMIT;
    const flick = Math.abs(dx) >= START * 4 && Math.abs(dx) / Math.max(ms, 1) >= FLICK;
    return far || flick ? Math.sign(dx) : 0;
  }

  // 0 at rest to 1 once letting go would answer the card
  function strength(dx, width) {
    return Math.min(1, Math.abs(dx) / (width * COMMIT));
  }

  class CardSwipe {
    constructor(card, tint, { canSwipe, onSwipe, onTap = () => {} }) {
      Object.assign(this, { card, tint, canSwipe, onSwipe, onTap, drag: null, press: null, dragged: false, flying: false });
      card.addEventListener("pointerdown", (e) => this.start(e));
      card.addEventListener("pointermove", (e) => this.move(e));
      card.addEventListener("pointerup", (e) => this.end(e));
      card.addEventListener("pointercancel", () => this.cancel());
      card.addEventListener("click", (e) => this.swallowClick(e), true);
    }

    width() {
      return this.card.offsetWidth || 300;
    }

    start(e) {
      this.dragged = false;
      this.press = { x: e.clientX, y: e.clientY, touch: e.pointerType === "touch" };
      const token = this.flying || e.button > 0 ? null : this.canSwipe();
      if (!token) return;
      this.drag = { x: e.clientX, y: e.clientY, t: e.timeStamp, dx: 0, active: false, id: e.pointerId, token };
    }

    move(e) {
      const d = this.drag;
      if (!d) return;
      d.dx = e.clientX - d.x;
      if (d.active || this.begins(d, Math.abs(e.clientY - d.y))) this.follow(d.dx);
    }

    // Mostly sideways: it's a swipe. Mostly up or down: leave it to the card's own scrolling.
    begins(d, dy) {
      if (Math.abs(d.dx) < START) return false;
      if (dy > Math.abs(d.dx)) { this.drag = null; return false; }
      d.active = true;
      if (this.card.setPointerCapture) this.card.setPointerCapture(d.id);
      this.card.classList.add("is-dragging");
      return true;
    }

    follow(dx) {
      const w = this.width();
      this.card.style.transform = `translateX(${dx}px) rotate(${(dx / w) * 10}deg)`;
      this.paint(Math.sign(dx), strength(dx, w));
    }

    paint(dir, amount) {
      this.tint.classList.toggle("good", dir > 0);
      this.tint.classList.toggle("again", dir < 0);
      this.tint.classList.toggle("ready", amount >= 1);
      this.tint.style.opacity = String(amount);
    }

    end(e) {
      if (this.isTap(e)) this.onTap();
      const d = this.drag;
      this.drag = null;
      if (!d || !d.active) return;
      this.dragged = true;
      const dir = decide(d.dx, this.width(), e.timeStamp - d.t);
      if (dir) this.flyOut(dir, d.token);
      else this.springBack();
    }

    // A finger lifted close to where it went down. (A mouse is left to the click.)
    isTap(e) {
      const p = this.press;
      this.press = null;
      return Boolean(p && p.touch && Math.abs(e.clientX - p.x) < START && Math.abs(e.clientY - p.y) < START);
    }

    cancel() {
      this.press = null;
      if (this.drag && this.drag.active) this.springBack();
      this.drag = null;
    }

    flyOut(dir, token) {
      this.flying = true;
      this.card.classList.remove("is-dragging");
      this.card.style.transform = `translateX(${dir * this.width() * 1.5}px) rotate(${dir * 20}deg)`;
      setTimeout(() => this.landed(dir, token), FLY_MS);
    }

    // The next card takes the old one's place straight away, without sliding back in.
    landed(dir, token) {
      this.card.classList.add("no-anim");
      this.springBack();
      this.flying = false;
      this.onSwipe(dir, token);
      void this.card.offsetWidth; // apply the reset before animations come back on
      this.card.classList.remove("no-anim");
    }

    springBack() {
      this.card.classList.remove("is-dragging");
      this.card.style.transform = "";
      this.paint(0, 0);
    }

    // A drag that ends on the card mustn't also count as a tap.
    swallowClick(e) {
      if (!this.dragged) return;
      this.dragged = false;
      e.stopImmediatePropagation();
      e.preventDefault();
    }
  }

  CardSwipe.decide = decide;
  CardSwipe.strength = strength;
  return CardSwipe;
})();
