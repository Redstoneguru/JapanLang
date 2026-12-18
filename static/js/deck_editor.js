(function () {
  const deckId = window.DECK_ID;
  const rows = document.getElementById("rows");
  const tpl = document.getElementById("row-tpl");
  const statusEl = document.getElementById("save-status");
  let dirty = false;

  function addRow(card = {}, focus = false) {
    const node = tpl.content.firstElementChild.cloneNode(true);
    if (card.id) node.dataset.id = card.id;
    for (const f of ["front", "reading", "back", "notes"]) node.querySelector("." + f).value = card[f] || "";
    node.querySelector(".remove").addEventListener("click", () => { node.remove(); markDirty(); });
    node.addEventListener("input", markDirty);
    // Enter on the last field of the last row adds a new row (fast entry, like Quizlet).
    node.querySelector(".back").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (node === rows.lastElementChild) addRow({}, true); else node.nextElementSibling.querySelector(".front").focus(); }
    });
    rows.appendChild(node);
    if (focus) node.querySelector(".front").focus();
    return node;
  }

  function markDirty() { dirty = true; statusEl.textContent = "Unsaved changes"; }

  function collect() {
    return [...rows.children]
      .map((node) => {
        const card = {};
        for (const f of ["front", "reading", "back", "notes"]) card[f] = node.querySelector("." + f).value.trim();
        if (node.dataset.id) card.id = Number(node.dataset.id);
        return card;
      })
      .filter((c) => c.front || c.back);
  }

  // A plain sentence instead of the server's raw reply.
  function saveError(e) {
    if (!e.status) return "Couldn't save: no connection. Your changes are still here; try again in a moment.";
    if (e.status === 403) return "Couldn't save: you may have been logged out. Log in again in another tab, then save.";
    if (e.status >= 500) return "Couldn't save: something went wrong on our side. Please try again in a minute.";
    const detail = e.data && e.data.detail;
    if (detail) return "Couldn't save: " + detail;
    return "Couldn't save: please check that every card has a front and a meaning, and that none is very long.";
  }

  // One save at a time: a second one (a double click, Cmd+S held down) would send the new
  // cards again before the first save gave them ids, making copies.
  let saving = false;

  async function save() {
    if (saving) return;
    saving = true;
    try { await saveCards(); } finally { saving = false; }
  }

  async function saveCards() {
    const cards = collect();
    const bad = cards.find((c) => !c.front || !c.back);
    if (bad) { statusEl.textContent = "Every card needs a front and a meaning."; return; }
    statusEl.textContent = "Saving…";
    try {
      await api.patch(`/api/decks/${deckId}/`, {
        title: document.getElementById("deck-title").value.trim() || "Untitled deck",
        description: document.getElementById("deck-description").value.trim(),
      });
      const saved = await api.put(`/api/decks/${deckId}/cards/`, cards);
      rows.replaceChildren();
      saved.forEach((c) => addRow(c));
      addRow();
      dirty = false;
      statusEl.textContent = `Saved ${saved.length} card${saved.length === 1 ? "" : "s"} ✓`;
    } catch (e) {
      statusEl.textContent = saveError(e);
    }
  }

  document.getElementById("add-row").addEventListener("click", () => addRow({}, true));
  document.getElementById("save").addEventListener("click", save);
  document.getElementById("deck-title").addEventListener("input", markDirty);
  document.getElementById("deck-description").addEventListener("input", markDirty);
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); }
  });
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  document.getElementById("bulk-add").addEventListener("click", () => {
    const box = document.getElementById("bulk");
    // Drop a trailing empty row so imported cards follow the existing ones.
    const last = rows.lastElementChild;
    if (last && !last.querySelector(".front").value && !last.querySelector(".back").value) last.remove();
    let n = 0;
    box.value.split(/\r?\n/).forEach((line) => {
      const card = parseBulkLine(line);
      if (card) { addRow(card); n++; }
    });
    addRow();
    box.value = "";
    if (n) markDirty();
    statusEl.textContent = `Added ${n} card${n === 1 ? "" : "s"} — remember to save.`;
  });

  api.get(`/api/decks/${deckId}/cards/`).then((cards) => {
    cards.forEach((c) => addRow(c));
    addRow({}, cards.length === 0);
  });
})();
