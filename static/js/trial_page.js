// The free trial page: the sign-up pop-up opens after the last card, with a word they can
// now read (static/js/first_word.js), and sends the answers with the form so they're
// saved to the new account.
// Must load before study.js, which announces "study:finished".

// showModal() focuses the first button, the × close, so a stray Space or Enter right
// after the last card would close the pop-up. Focus the pop-up itself instead.
function openModal(dialog) {
  if (dialog.open) return;
  dialog.showModal();
  dialog.focus();
}

if (typeof module !== "undefined") module.exports = { openModal };

if (typeof document !== "undefined") (function () {
  const dialog = document.querySelector("[data-signup-dialog]");
  const form = dialog.querySelector("form");
  dialog.close(); // open in the HTML only for browsers without scripts
  const open = () => openModal(dialog);

  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  document.querySelectorAll("[data-open-signup]").forEach((b) => b.addEventListener("click", open));

  document.addEventListener("study:finished", (e) => {
    document.body.classList.add("trial-finished");
    showCardCount(e.detail.unique);
    showFirstWord();
    open();
  });

  // "Your 20 cards aren't saved yet", "Save my 20 cards": the whole trial's count.
  function showCardCount(n) {
    if (!n) return;
    const text = n === 1 ? "1 card" : `${n} cards`;
    document.querySelectorAll("[data-trial-cards]").forEach((el) => { el.textContent = text; });
  }

  // The newest set: the cards this visit studied, or after a reload with nothing left to
  // study, the last set handed out.
  function showFirstWord() {
    const words = JSON.parse(document.getElementById("first-words").textContent);
    const source = window.trialSource, fronts = (cards) => cards.map((c) => c.front);
    const newest = source.fresh().length ? source.fresh() : source.cards().slice(-Number(dialog.dataset.trialSize));
    const word = window.firstWord.pick(words, fronts(source.cards()), fronts(newest));
    if (word) document.querySelectorAll("[data-first-word]").forEach((box) => window.firstWord.show(box, word));
  }

  // "Later": the tab opens its next set (static/js/trial_source.js); the form just counts the tap.
  function showLaterOrNotNow() {
    const more = window.trialSource.more();
    document.body.classList.toggle("trial-last-set", !more); // the word box steps back (app.css)
    document.querySelectorAll("[data-trial-later]").forEach((b) => { b.hidden = !more; });
    document.querySelectorAll("[data-trial-not-now]").forEach((b) => { b.hidden = more; });
  }
  showLaterOrNotNow();
  const later = document.getElementById("trial-later");
  if (later) later.addEventListener("submit", () => window.trialSource.openNextSet());

  form.addEventListener("submit", () => {
    form.querySelector("[name=trial_answers]").value = JSON.stringify(window.trialSource.answers());
  });
  if (dialog.hasAttribute("data-has-errors")) open();
})();
