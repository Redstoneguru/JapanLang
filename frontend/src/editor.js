// Collaborative lesson document editor.
// Tiptap (rich text) + Yjs (CRDT) + y-websocket provider, talking to the
// Django Channels consumer in documents/consumers.py.
import { Editor } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import Collaboration from "@tiptap/extension-collaboration";
import CollaborationCaret from "@tiptap/extension-collaboration-caret";
import Placeholder from "@tiptap/extension-placeholder";
import * as Y from "yjs";
import { WebsocketProvider } from "y-websocket";

const COLORS = ["#c2410c", "#0f766e", "#7c3aed", "#be185d", "#1d4ed8", "#4d7c0f"];

export function mountEditor({ element, toolbar, statusEl, peopleEl, docId, user }) {
  const ydoc = new Y.Doc();
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const provider = new WebsocketProvider(`${scheme}://${location.host}/ws/docs`, String(docId), ydoc, {
    maxBackoffTime: 5000,
  });
  const color = COLORS[user.id % COLORS.length];

  const editor = new Editor({
    element,
    extensions: [
      StarterKit.configure({ undoRedo: false }), // Yjs provides collaborative undo
      Collaboration.configure({ document: ydoc }),
      CollaborationCaret.configure({ provider, user: { name: user.name, color } }),
      Placeholder.configure({ placeholder: "Start writing… new vocab, grammar notes, homework" }),
    ],
    editorProps: { attributes: { class: "doc-body", spellcheck: "false", lang: "ja" } },
  });

  // --- connection status -------------------------------------------------
  const setStatus = (state, text) => {
    statusEl.dataset.state = state;
    statusEl.textContent = text;
  };
  setStatus("connecting", "Connecting…");
  provider.on("status", ({ status }) => {
    if (status === "connected") setStatus("connected", "Live");
    else if (status === "connecting") setStatus("connecting", "Reconnecting…");
    else setStatus("offline", "Offline – changes will sync when you reconnect");
  });
  provider.on("sync", (synced) => {
    if (synced) setStatus("connected", "Live · saved");
  });
  let saveTimer;
  ydoc.on("update", (_u, origin) => {
    if (origin === provider) return;
    if (provider.wsconnected) {
      setStatus("saving", "Saving…");
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => setStatus("connected", "Live · saved"), 1800);
    }
  });

  // --- who's here ---------------------------------------------------------
  const renderPeople = () => {
    const seen = new Map();
    provider.awareness.getStates().forEach((state) => {
      if (state.user) seen.set(state.user.name, state.user.color);
    });
    peopleEl.replaceChildren(
      ...[...seen].map(([name, c]) => {
        const chip = document.createElement("span");
        chip.className = "person";
        chip.style.setProperty("--c", c);
        chip.title = name;
        chip.textContent = name.slice(0, 1).toUpperCase();
        return chip;
      })
    );
  };
  provider.awareness.on("change", renderPeople);

  // --- toolbar ------------------------------------------------------------
  const commands = {
    bold: (c) => c.toggleBold(),
    italic: (c) => c.toggleItalic(),
    underline: (c) => c.toggleUnderline(),
    strike: (c) => c.toggleStrike(),
    h1: (c) => c.toggleHeading({ level: 1 }),
    h2: (c) => c.toggleHeading({ level: 2 }),
    h3: (c) => c.toggleHeading({ level: 3 }),
    bullet: (c) => c.toggleBulletList(),
    ordered: (c) => c.toggleOrderedList(),
    quote: (c) => c.toggleBlockquote(),
    code: (c) => c.toggleCode(),
    hr: (c) => c.setHorizontalRule(),
    undo: (c) => c.undo(),
    redo: (c) => c.redo(),
  };
  const activeChecks = {
    bold: () => editor.isActive("bold"),
    italic: () => editor.isActive("italic"),
    underline: () => editor.isActive("underline"),
    strike: () => editor.isActive("strike"),
    h1: () => editor.isActive("heading", { level: 1 }),
    h2: () => editor.isActive("heading", { level: 2 }),
    h3: () => editor.isActive("heading", { level: 3 }),
    bullet: () => editor.isActive("bulletList"),
    ordered: () => editor.isActive("orderedList"),
    quote: () => editor.isActive("blockquote"),
    code: () => editor.isActive("code"),
  };
  toolbar.addEventListener("mousedown", (e) => {
    const btn = e.target.closest("button[data-cmd]");
    if (!btn) return;
    e.preventDefault();
    commands[btn.dataset.cmd]?.(editor.chain().focus()).run();
  });
  const refreshToolbar = () => {
    toolbar.querySelectorAll("button[data-cmd]").forEach((btn) => {
      const check = activeChecks[btn.dataset.cmd];
      btn.classList.toggle("is-active", check ? check() : false);
    });
  };
  editor.on("selectionUpdate", refreshToolbar);
  editor.on("transaction", refreshToolbar);

  window.addEventListener("beforeunload", () => provider.destroy());
  return { editor, provider, ydoc };
}
