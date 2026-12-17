// Forms marked data-fresh-on-return show what the server sent, never ticks the browser
// kept: autocomplete="off" stops Chrome restoring them on reload, and this puts them back
// when the page comes back from the back/forward cache.
(function () {
  function freshen(doc) {
    doc.querySelectorAll("form[data-fresh-on-return]").forEach((form) => form.reset());
  }

  function wire(win) {
    win.addEventListener("pageshow", (event) => { if (event.persisted) freshen(win.document); });
  }

  if (typeof module !== "undefined") module.exports = { freshen, wire };
  else wire(window);
})();
