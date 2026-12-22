// Home page demo: tap a flashcard to flip it (front: Japanese, back: the answer).
// The first flip shows the way on to real cards (#demo-next), in space already kept for it.
document.querySelectorAll(".demo-card").forEach((card) => {
  card.addEventListener("click", () => {
    const flipped = card.classList.toggle("is-flipped");
    card.setAttribute("aria-pressed", String(flipped));
    const next = document.getElementById("demo-next");
    if (next) { next.classList.remove("is-waiting"); next.removeAttribute("aria-hidden"); }
  });
});
