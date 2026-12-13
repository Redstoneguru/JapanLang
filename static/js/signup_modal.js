// Study preview: the sign-up pop-up opens as the page loads. Closing it (×, Esc or a
// click outside) leaves the locked study page, whose button opens it again.
(function () {
  const dialog = document.querySelector("[data-signup-dialog]");
  if (!dialog) return;
  dialog.close();
  dialog.showModal();
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  document.querySelectorAll("[data-open-signup]").forEach((b) => b.addEventListener("click", () => dialog.showModal()));
})();
