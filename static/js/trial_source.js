// The free trial's cards and answers, all in the browser (no account yet). Plugs into
// the normal study page as its source (see serverSource in study.js). Answers are kept
// in sessionStorage so a refresh doesn't lose them, and sent with the sign-up form.
window.trialSource = (function () {
  const KEY = "jl-trial-answers";
  const cards = JSON.parse(document.getElementById("trial-cards").textContent);
  const ids = new Set(cards.map((c) => c.id));
  const answers = load().filter((a) => ids.has(a.card)); // drop answers for other decks' cards

  function load() {
    try { return JSON.parse(sessionStorage.getItem(KEY)) || []; } catch (e) { return []; }
  }

  function save() {
    try { sessionStorage.setItem(KEY, JSON.stringify(answers)); } catch (e) {}
  }

  function start() {
    const left = trialRule.unfinished(cards, answers);
    return Promise.resolve({ session: null, cards: left, finished: answers.length > 0 && !left.length });
  }

  function answer(card, a) {
    answers.push({ card: card.id, rating: a.rating, response_ms: a.response_ms, reading_shown: a.reading_shown });
    save();
    return Promise.resolve({ requeue: !trialRule.isLearned(answers, card.id) });
  }

  return {
    notes: false, start, answer,
    end: () => Promise.resolve(null),
    leave: () => {},
    answers: () => answers.slice(),
    forget: () => { try { sessionStorage.removeItem(KEY); } catch (e) {} },
  };
})();
