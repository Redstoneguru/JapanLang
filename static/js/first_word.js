// "You can read this manga sound effect now": after a set of free-trial cards, one real word
// made only from kana the visitor has learned, using at least one from the newest set if
// any word does (accounts/first_words.py lists them, best first). Only one-kana cards
// count as known kana, so vocabulary decks never show a word.
(function () {
  const kana = (text) => [...text];

  function knownKana(fronts) {
    return new Set(fronts.filter((f) => kana(f).length === 1));
  }

  function pick(words, learnedFronts, newestFronts) {
    const known = knownKana(learnedFronts), newest = knownKana(newestFronts);
    const readable = words.filter((w) => kana(w.text).every((k) => known.has(k)));
    return readable.find((w) => kana(w.text).some((k) => newest.has(k))) || readable[0] || null;
  }

  function label(word) {
    return word.sound ? "You can read this manga sound effect now" : "You can read this Japanese word now";
  }

  function show(box, word) {
    box.querySelector("[data-first-word-label]").textContent = label(word);
    box.querySelector("[data-first-word-text]").textContent = word.text;
    box.querySelector("[data-first-word-meaning]").textContent = `${word.romaji} · ${word.meaning}`;
    box.hidden = false;
  }

  const api = { pick, label, show, knownKana };
  if (typeof module !== "undefined") module.exports = api;
  else window.firstWord = api;
})();
