// <input type="checkbox" data-disables="#a, #b">: while it's ticked, the listed inputs
// are greyed out and switched off (so they aren't sent), along with their labels.
(function () {
  function apply(box) {
    document.querySelectorAll(box.dataset.disables).forEach((input) => {
      input.disabled = box.checked;
      const field = input.closest(".field");
      if (field) field.classList.toggle("is-disabled", box.checked);
    });
  }

  document.querySelectorAll("input[data-disables]").forEach((box) => {
    box.addEventListener("change", () => apply(box));
    apply(box);
  });
})();
