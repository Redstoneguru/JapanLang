// The free trial page: the sign-up pop-up opens after the last card (or from "create my
// account now") and sends the answers with the form so they're saved to the new account.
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

  document.addEventListener("study:finished", () => {
    document.body.classList.add("trial-finished");
    open();
  });

  form.addEventListener("submit", () => {
    form.querySelector("[name=trial_answers]").value = JSON.stringify(window.trialSource.answers());
  });
  if (dialog.hasAttribute("data-has-errors")) open();
})();
