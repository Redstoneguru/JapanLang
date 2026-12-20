// The free trial page: after each set of cards a pop-up offers a choice, save or keep
// going; "Save" shows the sign-up form, which sends the answers so they're saved to the
// new account. After the last set it goes straight to the form. Also shows a word they
// can now read (static/js/first_word.js).
// Must load before study.js, which announces "study:finished".

// showModal() focuses the first button, the × close, so a stray Space or Enter right
// after the last card would close the pop-up. Focus the pop-up itself instead.
function openModal(dialog) {
  if (dialog.open) return;
  dialog.showModal();
  dialog.focus();
}

// The pop-up's step: "choice" (save or keep going) or "form" (sign up). Starts at the top.
function showStep(dialog, step) {
  if (step === "choice") dialog.dataset.step = "choice";
  else delete dialog.dataset.step;
  dialog.scrollTop = 0;
}

// "Set 1 of 4 · Save any time"
function setLine({ set, of }) {
  return `Set ${set} of ${of} · Save any time`;
}

if (typeof module !== "undefined") module.exports = { openModal, showStep, setLine };

if (typeof document !== "undefined") (function () {
  const dialog = document.querySelector("[data-signup-dialog]");
  const form = dialog.querySelector("form");
  const all = (selector) => document.querySelectorAll(selector);
  dialog.close(); // open in the HTML only for browsers without scripts
  const open = (step) => { showStep(dialog, step); openModal(dialog); };

  all("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  all("[data-open-signup]").forEach((b) => b.addEventListener("click", () => open("form")));
  all("[data-show-choice]").forEach((b) => b.addEventListener("click", () => showStep(dialog, "choice")));

  document.addEventListener("study:finished", (e) => {
    document.body.classList.add("trial-finished");
    showCardCount(e.detail.unique);
    showFirstWord();
    open(window.trialSource.more() ? "choice" : "form");
  });

  // "Save my 20 cards": the whole trial's count.
  function showCardCount(n) {
    if (!n) return;
    const text = n === 1 ? "1 card" : `${n} cards`;
    all("[data-trial-cards]").forEach((el) => { el.textContent = text; });
  }

  // The newest set: the cards this visit studied, or after a reload with nothing left to
  // study, the last set handed out.
  function showFirstWord() {
    const words = JSON.parse(document.getElementById("first-words").textContent);
    const source = window.trialSource, fronts = (cards) => cards.map((c) => c.front);
    const newest = source.fresh().length ? source.fresh() : source.cards().slice(-Number(dialog.dataset.trialSize));
    const word = window.firstWord.pick(words, fronts(source.cards()), fronts(newest));
    if (word) all("[data-first-word]").forEach((box) => window.firstWord.show(box, word));
  }

  // More free sets left, or the last one done: the page's .if-more / .if-last (app.css).
  function showWhatsLeft() {
    document.body.classList.toggle("trial-last-set", !window.trialSource.more());
    const line = setLine(window.trialSource.position());
    all("[data-trial-set]").forEach((el) => { el.textContent = line; });
  }
  showWhatsLeft();
  const later = document.getElementById("trial-later");
  if (later) later.addEventListener("submit", () => window.trialSource.openNextSet());

  form.addEventListener("submit", () => {
    form.querySelector("[name=trial_answers]").value = JSON.stringify(window.trialSource.answers());
  });
  if (dialog.hasAttribute("data-has-errors")) open("form");
})();
