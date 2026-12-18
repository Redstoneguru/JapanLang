// Small page behaviours that used to be inline handlers (the Content-Security-Policy refuses
// onclick=... and friends, config/csp.py):
//   <select data-submit-on-change>  sends its form as soon as a choice is made
//   <input data-select-on-click>    selects its whole text when clicked (e.g. a link to copy)
document.addEventListener("change", (event) => {
  const field = event.target.closest && event.target.closest("[data-submit-on-change]");
  if (field && field.form) field.form.requestSubmit ? field.form.requestSubmit() : field.form.submit();
});
document.addEventListener("click", (event) => {
  const field = event.target.closest && event.target.closest("[data-select-on-click]");
  if (field) field.select();
});
