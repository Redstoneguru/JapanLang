// "Where are you starting?" on /start/: the tapped tile shows as selected for a moment,
// then the form goes. Without scripts the tiles just submit.
(function () {
  const PAUSE_MS = 220;

  function pauseFor(reducedMotion) {
    return reducedMotion ? 0 : PAUSE_MS;
  }

  function markChosen(form, button) {
    form.classList.add("has-choice");
    button.classList.add("is-chosen");
    form.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  }

  function keepAnswer(form, button, doc) {
    const answer = doc.createElement("input");
    Object.assign(answer, { type: "hidden", name: button.name, value: button.value });
    answer.setAttribute("data-start-answer", "");
    form.appendChild(answer);
  }

  // Back to this page from the next one: the browser may restore it as it was left
  // (tile selected, buttons disabled), so it's made fresh again.
  function reset(form) {
    form.classList.remove("has-choice");
    form.querySelectorAll(".is-chosen").forEach((b) => b.classList.remove("is-chosen"));
    form.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    form.querySelectorAll("[data-start-answer]").forEach((input) => input.remove());
  }

  function choose(form, button, env) {
    keepAnswer(form, button, env.document);  // disabled buttons aren't sent
    markChosen(form, button);
    env.setTimeout(() => form.submit(), pauseFor(env.reducedMotion));
  }

  function wire(env) {
    const form = env.document.querySelector("[data-start-choices]");
    if (!form) return;
    form.addEventListener("submit", (event) => {
      if (!event.submitter || form.classList.contains("has-choice")) return;
      event.preventDefault();
      choose(form, event.submitter, env);
    });
    env.window.addEventListener("pageshow", (event) => { if (event.persisted) reset(form); });
  }

  const api = { pauseFor, markChosen, keepAnswer, reset, choose, PAUSE_MS };
  if (typeof module !== "undefined") module.exports = api;
  else wire({ document, window, setTimeout: window.setTimeout.bind(window),
              reducedMotion: window.matchMedia("(prefers-reduced-motion: reduce)").matches });
})();
