// The phone header's ☰ button: opens and closes the menu (page links, settings, log out).
// On wider screens the button is hidden and the menu is always shown (static/css/app.css).
(function () {
  function setOpen(button, panel, open) {
    button.setAttribute("aria-expanded", String(open));
    panel.classList.toggle("is-open", open);
  }

  function bindMenu(button, panel, doc) {
    button.addEventListener("click", () => setOpen(button, panel, button.getAttribute("aria-expanded") !== "true"));
    doc.addEventListener("keydown", (e) => {
      if (e.key === "Escape") setOpen(button, panel, false);
    });
  }

  const api = { bindMenu };
  if (typeof module !== "undefined") module.exports = api;
  else {
    const button = document.querySelector("[data-nav-toggle]");
    if (button) bindMenu(button, document.getElementById(button.getAttribute("aria-controls")), document);
  }
})();
