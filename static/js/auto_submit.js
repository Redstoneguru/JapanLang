// Submits <form data-auto-submit> as soon as the page opens. Used by the trial
// confirmation link: people only need to click the link in their email, while link
// checkers that open links without running scripts can't confirm anything.
document.querySelectorAll("form[data-auto-submit]").forEach((form) => {
  const button = form.querySelector("button[type=submit]");
  if (button) button.disabled = true;
  HTMLFormElement.prototype.submit.call(form);
  setTimeout(() => { if (button) button.disabled = false; }, 4000);
});
