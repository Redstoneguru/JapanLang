// The free trial's rule for new cards, the same as the app's: a card keeps coming
// back until it's answered "Got it" twice in a row ("Forgot" starts it over).
// Mirrored on the server in accounts/trial_cards.py; both must equal the number of
// LEARNING_STEPS in flashcards/srs.py (accounts/tests/test_rule_in_step.py checks). Tested with Node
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

  // For the dots on a card: "Got it"s in a row so far, 2 once learned (flashcards/learning_progress.py).
  function progress(answers, cardId) {
    return Math.min(streak(answers, cardId), GOT_IT_IN_A_ROW);
  }

  function unfinished(cards, answers) {
    return cards.filter((c) => !isLearned(answers, c.id));
  }

  // How the whole trial went, from every answer saved so far (they survive a reload and
  // "Later", so this covers every set): cards seen, how many were right the first time
  // (anything but "Forgot"), how many "Forgot"s, and minutes spent answering (at least 1).
  function summary(answers) {
    const first = new Map();
    for (const a of answers) if (!first.has(a.card)) first.set(a.card, a.rating >= 2);
    const ms = answers.reduce((sum, a) => sum + (a.response_ms || 0), 0);
    return { unique: first.size, right: [...first.values()].filter(Boolean).length,
             forgot: answers.filter((a) => a.rating === 1).length, minutes: Math.max(1, Math.round(ms / 60000)) };
  }

  const rule = { GOT_IT_IN_A_ROW, streak, progress, isLearned, unfinished, summary };
  if (typeof module !== "undefined" && module.exports) module.exports = rule;
  else root.trialRule = rule;
})(this);
