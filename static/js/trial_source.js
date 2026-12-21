// The free trial's cards and answers, all in the browser (no account yet). Plugs into
// the normal study page as its source (see serverSource in study.js). Answers are kept
// in sessionStorage so a refresh doesn't lose them, and sent with the sign-up form.
//
// One trial per tab: once a card has been answered, the tab keeps those cards. Picking
// other decks afterwards brings the same cards back, with their answers, rather than new
// ones (the picks still decide the account's decks). Before any answer, new picks give
// new cards.
//
// Sets: the server sends a deck's first few sets of cards; the tab studies as many sets
// as it has opened (one to start; "Keep going" after a set opens the next, up to
// TRIAL.maxSets). The count lives in the tab, so a new tab always starts with one set.
// A kept trial grows only with cards from its own deck. The server accepts answers for
// every card it has handed out (trial_cards.py).
window.trialSource = (function () {
  const KEY = "jl-trial-answers";
  const CARDS_KEY = "jl-trial-cards";
  const SETS_KEY = "jl-trial-sets";
  const { size: SET_SIZE, maxSets: MAX_SETS } = window.TRIAL || { size: 5, maxSets: 4 };
  const served = JSON.parse(document.getElementById("trial-cards").textContent);
  const kept = load(CARDS_KEY);
  const keptAnswers = answersFor(kept, load(KEY));
  const locked = keptAnswers.length > 0;
  const sets = Math.min(Math.max(Number(load(SETS_KEY)) || 1, 1), MAX_SETS);
  const newer = locked ? newerCards(kept, served) : served;
  const base = locked ? kept : [];
  const cards = base.concat(newer.slice(0, Math.max(0, sets * SET_SIZE - base.length)));
  const moreOnOffer = sets < MAX_SETS && base.length + newer.length > cards.length;
  let fresh = [];
  const answers = locked ? keptAnswers : answersFor(served, load(KEY));

  function load(key) {
    try { return JSON.parse(sessionStorage.getItem(key)) || []; } catch (e) { return []; }
  }

  function store(key, value) {
    try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
  }

  // The served cards a kept trial hasn't got yet, from its own deck only.
  function newerCards(keptCards, servedCards) {
    const decks = new Set(keptCards.map((c) => c.deck_title));
    const ids = new Set(keptCards.map((c) => c.id));
    return servedCards.filter((c) => decks.has(c.deck_title) && !ids.has(c.id));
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

  // Which set this is, of how many the tab can open (fewer for a small deck).
  function position() {
    const set = Math.ceil(cards.length / SET_SIZE);
    const available = Math.min(MAX_SETS, Math.ceil((base.length + newer.length) / SET_SIZE));
    return { set, of: Math.max(set, available) };
  }

  store(CARDS_KEY, cards);
  if (locked) showDeckName();

  function start() {
    const left = trialRule.unfinished(cards, answers);
    fresh = left.slice();
    const withProgress = left.map((c) => ({ ...c, progress: trialRule.progress(answers, c.id) }));
    return Promise.resolve({ session: null, cards: withProgress, finished: answers.length > 0 && !left.length });
  }

  function answer(card, a) {
    answers.push({ card: card.id, rating: a.rating, response_ms: a.response_ms, reading_shown: a.reading_shown });
    save();
    return Promise.resolve({ requeue: !trialRule.isLearned(answers, card.id), progress: trialRule.progress(answers, card.id) });
  }

  return {
    notes: false, start, answer,
    end: () => Promise.resolve(null),
    leave: () => {},
    answers: () => answers.slice(),
    summary: () => trialRule.summary(answers), // the whole trial, every set, for the results
    cards: () => cards.slice(),
    more: () => moreOnOffer, // can "Keep going" open another set?
    position, // { set, of }: "Set 1 of 4"
    openNextSet: () => store(SETS_KEY, sets + 1),
    fresh: () => fresh.slice(), // the cards this visit started with: the newest set
    locked,
    forget: () => {
      try { [KEY, CARDS_KEY, SETS_KEY].forEach((k) => sessionStorage.removeItem(k)); } catch (e) {}
    },
  };
})();
