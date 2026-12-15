// Turns one pasted line into a card: tabs (spreadsheets, Quizlet) are split exactly; with
// commas, the middle part is only taken as the reading when it's all kana, so a meaning
// like "to eat, to have a meal" stays whole. Returns null for a line that isn't a card.
(function (root) {
  const KANA = /^[぀-ヿー\s・]+$/;

  function fromTabs(parts) {
    if (parts.length >= 3) return { front: parts[0], reading: parts[1], back: parts.slice(2).join("\t").trim() };
    return parts.length === 2 ? { front: parts[0], back: parts[1] } : null;
  }

  function fromCommas(parts) {
    if (parts.length < 2) return null;
    if (parts.length >= 3 && KANA.test(parts[1])) return { front: parts[0], reading: parts[1], back: parts.slice(2).join(", ") };
    return { front: parts[0], back: parts.slice(1).join(", ") };
  }

  function parseBulkLine(line) {
    if (!line.trim()) return null;
    const tabbed = line.includes("\t");
    const parts = line.split(tabbed ? "\t" : ",").map((s) => s.trim());
    const card = tabbed ? fromTabs(parts) : fromCommas(parts);
    return card && card.front && card.back ? card : null;
  }

  root.parseBulkLine = parseBulkLine;
  if (typeof module !== "undefined") module.exports = { parseBulkLine };
})(typeof window !== "undefined" ? window : globalThis);
