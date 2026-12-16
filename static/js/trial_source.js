// The free trial's cards and answers, all in the browser (no account yet). Plugs into
// the normal study page as its source (see serverSource in study.js). Answers are kept
// in sessionStorage so a refresh doesn't lose them, and sent with the sign-up form.
//
// One trial per tab: once a card has been answered, the tab keeps those cards. Picking
// other decks afterwards brings the same cards back, with their answers, rather than new
// ones (the picks still decide the account's decks). Before any answer, new picks give
// new cards. The server accepts answers for every card it has handed out (trial_cards.py).
window.trialSource = (function () {
  const KEY = "jl-trial-answers";
  const CARDS_KEY = "jl-trial-cards";
  const served = JSON.parse(document.getElementById("trial-cards").textContent);
  const kept = load(CARDS_KEY);
  const keptAnswers = answersFor(kept, load(KEY));
  const locked = keptAnswers.length > 0;
  const cards = locked ? kept : served;
  const answers = locked ? keptAnswers : answersFor(served, load(KEY));

  function load(key) {
    try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; }
  }

  function store(key, value) {
    try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
  }

  function answersFor(someCards, someAnswers) {
    const ids = new Set(someCards.map((c) => c.id));
    return someAnswers.filter((a) => ids.has(a.card));
  }

  function save() {
    store(KEY, answers);
  }

  function showDeckName() {
    const label = document.getElementById("study-label");
    if (label) label.textContent = [...new Set(cards.map((c) => c.deck_title))].join(", ");
  }

  store(CARDS_KEY, cards);
  if (locked) showDeckName();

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
    locked,
    forget: () => { try { sessionStorage.removeItem(KEY); sessionStorage.removeItem(CARDS_KEY); } catch (e) {} },
  };
})();
