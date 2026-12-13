// Home page demo: tap a flashcard to flip it (front: Japanese, back: the answer).
document.querySelectorAll(".demo-card").forEach((card) => {
  card.addEventListener("click", () => {
    const flipped = card.classList.toggle("is-flipped");
    card.setAttribute("aria-pressed", String(flipped));
  });
});
