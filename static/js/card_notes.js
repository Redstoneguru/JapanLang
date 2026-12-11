// A student's own note on a flashcard: shown under the card, with an inline editor.
// cardNotes.mount(el, cardId, text, onSaved?) — empty text deletes the note.
window.cardNotes = (function () {
  const HTML = `
    <div class="my-note-view">
      <span class="my-note-label">My note</span>
      <p class="my-note-text" hidden></p>
      <button type="button" class="link-btn" data-edit></button>
    </div>
    <form class="my-note-form" hidden>
      <textarea rows="3" maxlength="2000" placeholder="A mnemonic, an example sentence, anything that helps you remember"></textarea>
      <div class="row">
        <button class="btn small primary" type="submit">Save</button>
        <button class="link-btn" type="button" data-cancel>Cancel</button>
        <span class="faint" data-status></span>
      </div>
    </form>`;

  function build(el) {
    el.classList.add("my-note");
    el.innerHTML = HTML;
    const q = (s) => el.querySelector(s);
    return { view: q(".my-note-view"), label: q(".my-note-label"), text: q(".my-note-text"), edit: q("[data-edit]"), form: q("form"),
             area: q("textarea"), cancel: q("[data-cancel]"), status: q("[data-status]") };
  }

  function show(p, text) {
    p.text.textContent = text;
    p.text.hidden = !text;
    p.label.hidden = !text;
    p.edit.textContent = text ? "Edit note" : "+ Add a note";
  }

  function setEditing(p, editing, text) {
    p.form.hidden = !editing;
    p.view.hidden = editing;
    p.status.textContent = "";
    if (editing) { p.area.value = text; p.area.focus(); }
  }

  async function save(p, cardId) {
    p.status.textContent = "Saving…";
    try {
      return (await api.put(`/api/cards/${cardId}/note/`, { text: p.area.value })).text;
    } catch (e) {
      p.status.textContent = "Couldn't save. Please try again.";
      throw e;
    }
  }

  function mount(el, cardId, text, onSaved) {
    const p = build(el);
    let current = text || "";
    show(p, current);
    p.edit.addEventListener("click", () => setEditing(p, true, current));
    p.cancel.addEventListener("click", () => setEditing(p, false));
    p.form.addEventListener("submit", async (e) => {
      e.preventDefault();
      current = await save(p, cardId);
      show(p, current);
      setEditing(p, false);
      if (onSaved) onSaved(current);
    });
  }

  return { mount };
})();
