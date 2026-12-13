// The free trial's rule for new cards, the same as the app's: a card keeps coming
// back until it's answered "Got it" twice in a row ("Forgot" starts it over).
// Mirrored on the server in accounts/trial_cards.py. Tested with Node
// (accounts/tests/js/trial_rule.test.js).
(function (root) {
  const GOT_IT_IN_A_ROW = 2;
  const GOT_IT = 3;

  function streak(answers, cardId) {
    let n = 0;
    for (const a of answers) if (a.card === cardId) n = a.rating === GOT_IT ? n + 1 : 0;
    return n;
  }

  function isLearned(answers, cardId) {
    return streak(answers, cardId) >= GOT_IT_IN_A_ROW;
  }

  function unfinished(cards, answers) {
    return cards.filter((c) => !isLearned(answers, c.id));
  }

  const rule = { GOT_IT_IN_A_ROW, streak, isLearned, unfinished };
  if (typeof module !== "undefined" && module.exports) module.exports = rule;
  else root.trialRule = rule;
})(this);
