// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { pick, label, show } = require("../first_word.js");

const words = [
  { text: "くすくす", romaji: "kusu kusu", meaning: "giggling", sound: true },
  { text: "おいおい", romaji: "oi oi", meaning: "hey hey", sound: true },
  { text: "あい", romaji: "ai", meaning: "love", sound: false },
  { text: "すし", romaji: "sushi", meaning: "sushi", sound: false },
];
const set1 = [..."あいうえお"], set2 = [..."かきくけこ"], set3 = [..."さしすせそ"];

test("after the first set, the best word made of those kana", () => {
  assert.strictEqual(pick(words, set1, set1).text, "おいおい");
});

test("a later set gets a word that uses one of its new kana", () => {
  const known = [...set1, ...set2, ...set3];
  assert.strictEqual(pick(words, known, set3).text, "くすくす");
});

test("with no word using the newest kana, any readable word will do", () => {
  assert.strictEqual(pick(words, [...set1, ...set2], set2).text, "おいおい");
});

test("vocabulary cards never count as known kana", () => {
  assert.strictEqual(pick(words, ["あい", "すし"], ["あい"]), null);
});

test("the label says what kind of word it is", () => {
  assert.strictEqual(label(words[0]), "You can read this manga sound effect now");
  assert.strictEqual(label(words[2]), "You can read this Japanese word now");
});

test("show fills the box and reveals it", () => {
  const parts = {};
  const box = { hidden: true, querySelector: (sel) => (parts[sel] = parts[sel] || { textContent: "" }) };
  show(box, words[2]);
  assert.strictEqual(box.hidden, false);
  assert.strictEqual(parts["[data-first-word-text]"].textContent, "あい");
  assert.strictEqual(parts["[data-first-word-meaning]"].textContent, "ai · love");
});
