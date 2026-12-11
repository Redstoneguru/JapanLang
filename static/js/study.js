(function () {
  const { deckId, mode } = window.STUDY;
  const $ = (id) => document.getElementById(id);
  const cardEl = $("card"), ratingsEl = $("ratings");
  const reverseBox = $("reverse");

  let session = null;
  let queue = [];
  let initialCount = 0;
  let current = null;
  let shownAt = 0;
  let flipped = false;
  let busy = false;
  const stats = { reviewed: 0, correct: 0, forgot: 0, started: Date.now() };
  const firstTry = new Map(); // card id -> was the first answer correct?

  try { reverseBox.checked = localStorage.getItem("jl-reverse") === "1"; } catch (e) {}
  reverseBox.addEventListener("change", () => {
    try { localStorage.setItem("jl-reverse", reverseBox.checked ? "1" : "0"); } catch (e) {}
    if (current && !flipped) render();
  });

  function render() {
    const c = current;
    const reverse = reverseBox.checked;
    const front = reverse ? c.back : c.front;
    $("front").textContent = front;
    $("front").classList.toggle("long", front.length > 8);
    $("front").classList.toggle("jp", !reverse);
    $("reading").textContent = reverse ? c.front + (c.reading ? `（${c.reading}）` : "") : c.reading;
    $("back").textContent = reverse ? "" : c.back;
    $("notes").textContent = c.notes || "";
    $("badge").innerHTML = c.is_new ? '<span class="tag accent">New</span>' : "";
    $("deck-label").textContent = deckId ? "" : c.deck_title || "";
    cardEl.classList.remove("flipped");
    ratingsEl.classList.remove("show");
    flipped = false;
    shownAt = performance.now();
    updateProgress();
    cardEl.focus();
  }

  async function next() {
    if (!queue.length && pending.size) await Promise.allSettled([...pending]);
    current = queue.shift();
    if (!current) return finish();
    render();
  }

  function updateProgress() {
    const left = queue.length + (current ? 1 : 0);
    $("bar").style.width = `${Math.max(0, ((initialCount - left) / Math.max(1, initialCount)) * 100)}%`;
    $("counter").textContent = `${left} left`;
  }

  function flip() {
    if (!current || flipped) return;
    flipped = true;
    cardEl.classList.add("flipped");
    ratingsEl.classList.add("show");
  }

  const pending = new Set();

  function rate(rating) {
    if (!flipped || busy || !current) return;
    busy = true;
    const card = current;
    const responseMs = Math.round(performance.now() - shownAt);
    stats.reviewed++;
    if (rating >= 2) stats.correct++;
    if (rating === 1) stats.forgot++;
    if (!firstTry.has(card.id)) firstTry.set(card.id, rating >= 2);
    const req = api
      .post("/api/reviews/", { card: card.id, session, rating, response_ms: responseMs })
      .then((res) => {
        // The server decides: forgotten cards, and new cards still in their
        // learning steps, come back later in this session.
        if (res.requeue) {
          const at = Math.min(queue.length, 3 + Math.floor(Math.random() * 3));
          queue.splice(at, 0, { ...card, is_new: false });
          initialCount++;
          updateProgress();
        }
      })
      .catch((e) => console.error("Review not saved", e))
      .finally(() => pending.delete(req));
    pending.add(req);
    busy = false;
    next();
  }

  async function finish() {
    current = null;
    $("bar").style.width = "100%";
    $("counter").textContent = "Done";
    $("study").hidden = true;
    $("done").hidden = false;
    let minutes = Math.max(1, Math.round((Date.now() - stats.started) / 60000));
    if (session) {
      try {
        const r = await api.post(`/api/sessions/${session}/end/`);
        minutes = Math.max(1, Math.round(r.duration_seconds / 60));
      } catch (e) {}
    }
    const unique = firstTry.size;
    const right = [...firstTry.values()].filter(Boolean).length;
    const tiles = [
      [unique, "cards studied"],
      [unique ? Math.round((100 * right) / unique) + "%" : "–", "right first try"],
      [stats.forgot, "times “Forgot”"],
      [minutes + " min", "study time"],
    ];
    $("summary").innerHTML = tiles
      .map(([v, l]) => `<div class="stat"><div class="value">${escapeHtml(v)}</div><div class="label">${escapeHtml(l)}</div></div>`)
      .join("");
  }

  cardEl.addEventListener("click", flip);
  ratingsEl.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-rating]");
    if (b) rate(Number(b.dataset.rating));
  });
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT") return;
    if (e.key === " " || e.key === "Enter") { e.preventDefault(); flip(); }
    // 1 / ← = Forgot, 2 / → = Got it
    else if (e.key === "1" || e.key === "ArrowLeft") rate(1);
    else if (e.key === "2" || e.key === "ArrowRight") rate(3);
  });
  window.addEventListener("pagehide", () => {
    // Leaving mid-session still records when they stopped.
    if (session && current) {
      fetch(`/api/sessions/${session}/end/`, {
        method: "POST", keepalive: true, credentials: "same-origin",
        headers: { "X-CSRFToken": (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "" },
      });
    }
  });

  const EMPTY = {
    new: "No new cards right now: you've hit today's limit or seen every card in your decks.",
    review: "Nothing is due right now. Extra practice is unlocked on each deck's page.",
    practice: "No learned cards to practice yet. Study some new cards first.",
  };
  function showEmpty(message) {
    $("study").hidden = true;
    $("done").hidden = false;
    $("done").querySelector(".big").textContent = "全部終わり！";
    $("done").querySelector("p").textContent = message;
    $("counter").textContent = "";
  }

  api
    .post("/api/study/", deckId ? { mode, deck: deckId } : { mode })
    .then((data) => {
      session = data.session;
      queue = data.cards;
      initialCount = queue.length;
      if (!queue.length) return showEmpty(EMPTY[mode]);
      next();
    })
    .catch((e) => showEmpty(e.message));
})();
