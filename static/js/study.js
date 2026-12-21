(function () {
  const { deckId, mode } = window.STUDY;
  const browserZone = () => {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return ""; }
  };
  const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";
  const answerId = () => {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80; // version 4, RFC 4122 variant
    const hex = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  };

  // Where cards come from and answers go. Normally the server; the free trial on
  // /start/study/ passes its own (static/js/trial_source.js) that keeps everything
  // in the browser. Each method returns a promise like the server's replies.
  const serverSource = {
    notes: true,
    start: () => api.post("/api/study/", { mode, ...(deckId ? { deck: deckId } : {}), time_zone: browserZone() }),
    // One id per answer, kept across retries, so an answer whose reply was lost is saved once.
    answer: (card, answer) => {
      const body = { card: card.id, client_id: answerId(), ...answer };
      return withRetry(() => api.post("/api/reviews/", body));
    },
    end: (session) => (session ? api.post(`/api/sessions/${session}/end/`, { finished: true }) : Promise.resolve(null)),
    leave: (session) => fetch(`/api/sessions/${session}/end/`, {
      method: "POST", keepalive: true, credentials: "same-origin", headers: { "X-CSRFToken": csrf() },
    }),
  };
  const source = window.STUDY.source || serverSource;
  const $ = (id) => document.getElementById(id);
  const cardEl = $("card"), ratingsEl = $("ratings");
  const autoReadingBox = $("auto-reading");
  const frontReadingEl = $("front-reading");
  const noteEl = $("my-note");

  let session = null;
  let queue = [];
  let initialCount = 0;
  let current = null;
  let shownAt = 0;
  let flipped = false;
  let busy = false;
  let readingShown = false; // did the student see the reading before flipping this card? (logged)
  let readingVisible = false; // is it on the front right now?
  const stats = { reviewed: 0, correct: 0, forgot: 0, started: Date.now() };
  const firstTry = new Map(); // card id -> was the first answer correct?
  let endReply = null; // the server's reply when the session ended: the streak for the results

  // Remembered in this browser (static/js/study_prefs.js); the trial's tick carries on after sign-up.
  let storage = { getItem: () => null, setItem() {} }; // blocked storage: the box still works, unsaved
  try { storage = window.localStorage || storage; } catch (e) {}
  // New sessions only: each card's way to "learned" (static/js/new_card_progress.js).
  const newProgress = mode === "new" && window.NewCardProgress
    ? new NewCardProgress({ tipEl: $("learn-tip"), storage }) : null;
  // The end-of-session results (static/js/session_results.js); the free trial keeps its own tiles.
  const sessionResults = window.SessionResults && $("results")
    ? new SessionResults({ resultsEl: $("results"), headlineEl: $("done-headline") }) : null;
  // This tab only: the review part's results wait here while its New session runs.
  let tabStorage = null;
  try { tabStorage = window.sessionStorage || null; } catch (e) {}
  window.studyPrefs.bindPref(autoReadingBox, "jl-auto-reading", () => {
    if (current && !flipped) setReadingVisible(autoReadingBox.checked);
  }, storage);

  function canShowReading() {
    return Boolean(current && current.reading);
  }

  function updateReading() {
    const show = readingVisible && canShowReading();
    if (show) readingShown = true;
    frontReadingEl.textContent = show ? current.reading : "";
    frontReadingEl.hidden = !show;
  }

  function setReadingVisible(visible) {
    readingVisible = visible;
    updateReading();
  }

  function showReading() {
    if (flipped || !canShowReading()) return;
    setReadingVisible(true);
    cardEl.focus();
  }

  function fillCard(c) {
    $("front").textContent = c.front;
    $("front").classList.toggle("long", c.front.length > 8);
    $("reading").textContent = c.reading;
    $("back").textContent = c.back;
    $("notes").textContent = c.notes || "";
    $("badge").innerHTML = newProgress ? newProgress.badgeHtml(c) : c.is_new ? '<span class="tag accent">New</span>' : "";
    $("deck-label").textContent = deckId ? "" : c.deck_title || "";
  }

  // The student's own note: editable once the card is flipped.
  function rememberNote(cardId, text) {
    queue.filter((c) => c.id === cardId).forEach((c) => { c.my_note = text; });
  }

  function mountNote(c) {
    noteEl.hidden = true;
    if (!source.notes) return;
    cardNotes.mount(noteEl, c.id, c.my_note, (text) => { c.my_note = text; rememberNote(c.id, text); });
  }

  function render() {
    fillCard(current);
    if (newProgress) newProgress.shown(current);
    mountNote(current);
    cardEl.classList.remove("flipped");
    ratingsEl.classList.remove("show");
    flipped = false;
    updateReading();
    shownAt = performance.now();
    updateProgress();
    cardEl.focus();
  }

  async function next() {
    // While the last answers are being saved there's no card to answer: a double tap on the
    // last card would otherwise send it twice and end the session before it came back.
    current = null;
    if (!queue.length && pending.size) await Promise.allSettled([...pending]);
    current = queue.shift();
    readingShown = false;
    readingVisible = autoReadingBox.checked;
    if (!current) return finish();
    render();
  }

  // The bar moves only when a card is finished: answered and not coming back this session.
  // Cards answered but not yet heard back from the server still count as left: the
  // server may send them back into the pile, and counting them down early made the
  // number flicker (9 left, then 10 again).
  function updateProgress() {
    if (newProgress) return showLearned();
    const left = queue.length + (current ? 1 : 0) + pending.size;
    $("bar").style.width = `${Math.max(0, ((initialCount - left) / Math.max(1, initialCount)) * 100)}%`;
    $("counter").textContent = `${left} left`;
  }

  function showLearned() {
    $("bar").style.width = `${newProgress.barShare() * 100}%`;
    $("counter").textContent = newProgress.counterText();
  }

  function flip() {
    if (!current || flipped) return;
    flipped = true;
    noteEl.hidden = !source.notes;
    cardEl.classList.add("flipped");
    ratingsEl.classList.add("show");
  }

  const pending = new Set();

  function rate(rating) {
    if (!flipped || busy || !current) return;
    busy = true;
    if ($("mode-switch")) $("mode-switch").hidden = true; // "Now: new cards" is for the first card only
    const card = current;
    const responseMs = Math.round(performance.now() - shownAt);
    stats.reviewed++;
    if (rating >= 2) stats.correct++;
    if (rating === 1) stats.forgot++;
    if (!firstTry.has(card.id)) firstTry.set(card.id, rating >= 2);
    const req = source
      .answer(card, { session, rating, response_ms: responseMs, reading_shown: readingShown })
      .then((res) => {
        if (newProgress) newProgress.answered(card, res);
        // The server decides: forgotten cards, and new cards still in their
        // learning steps, come back later in this session.
        if (res.requeue) {
          const at = Math.min(queue.length, 3 + Math.floor(Math.random() * 3));
          queue.splice(at, 0, { ...card, is_new: false }); // still to finish: the bar doesn't move
        }
      })
      .catch((e) => { console.error("Review not saved", e); showSaveFailed(); })
      .finally(() => {
        pending.delete(req);
        if (current) updateProgress();
      });
    pending.add(req);
    busy = false;
    next();
  }

  function showSaveFailed() {
    const el = document.getElementById("connection-banner");
    if (!el) return;
    el.textContent = "Some answers couldn't be saved. Check your connection; cards you answered may come up again.";
    el.hidden = false;
  }

  // The results: this session's, or a source's own (the free trial counts every set,
  // across reloads and "Later").
  async function finish() {
    if (canContinueToNew()) return continueToNew();
    showDoneBox();
    const minutes = await endSession();
    const results = source.summary ? source.summary() : sessionSummary(minutes);
    document.dispatchEvent(new CustomEvent("study:finished", { detail: results }));
    if (sessionResults) sessionResults.render(resultsFor(results));
    else showSummary(results);
  }

  function resultsFor({ unique, right }) {
    return { mode, learned: newProgress ? newProgress.learned() : 0, remembered: percent(right, unique),
             streak: endReply && endReply.streak, review: reviewPart() };
  }

  const percent = (part, whole) => (whole ? Math.round((100 * part) / whole) : 0);

  // A New session that reviews ran straight on into (its page has the "reviews done" line)
  // shows the review part too. Taking it also clears an old one left by an abandoned sitting.
  function reviewPart() {
    if (mode !== "new") return null;
    const recap = SessionResults.takeRecap(tabStorage);
    return $("mode-switch") ? recap : null;
  }

  function saveReviewPart(minutes) {
    const { unique, right } = sessionSummary(minutes);
    SessionResults.saveRecap(tabStorage, { reviewed: unique, remembered: percent(right, unique) });
  }

  // Reviews done and new cards waiting (the page sets data-continue): no stop in between,
  // the New session starts and its first card says reviews are done.
  function canContinueToNew() {
    return mode === "review" && Boolean($("done").dataset.continue) && firstTry.size > 0;
  }

  async function continueToNew() {
    current = null;
    $("bar").style.width = "100%";
    $("counter").textContent = "Done";
    const minutes = await endSession();
    if (window.SessionResults) saveReviewPart(minutes);
    window.location.assign(`${$("done").dataset.continue}&reviewed=${firstTry.size}`);
  }

  function showDoneBox() {
    current = null;
    $("bar").style.width = "100%";
    $("counter").textContent = "Done";
    $("study").hidden = true;
    $("done").hidden = false;
  }

  async function endSession() {
    let minutes = Math.max(1, Math.round((Date.now() - stats.started) / 60000));
    try {
      const r = await source.end(session);
      endReply = r;
      if (r) minutes = Math.max(1, Math.round(r.duration_seconds / 60));
      if (r && r.nudge) showNudge(r.nudge);
    } catch (e) {}
    return minutes;
  }

  function sessionSummary(minutes) {
    const right = [...firstTry.values()].filter(Boolean).length;
    return { unique: firstTry.size, right, forgot: stats.forgot, minutes };
  }

  function showSummary({ unique, right, forgot, minutes }) {
    const tiles = [
      [unique, "cards studied"],
      [unique ? Math.round((100 * right) / unique) + "%" : "–", "right first try"],
      [forgot, "times “Forgot”"],
      [minutes + " min", "study time"],
    ];
    $("summary").innerHTML = tiles
      .map(([v, l]) => `<div class="stat"><div class="value">${escapeHtml(v)}</div><div class="label">${escapeHtml(l)}</div></div>`)
      .join("");
  }

  // A free learner's invitation to book a trial (leads/nudges.py decides if and which).
  function showNudge(n) {
    const slot = $("nudge-slot");
    if (!slot) return;
    slot.innerHTML = `<p>${escapeHtml(n.text)}</p><a class="btn primary" href="${escapeHtml(n.url)}">${escapeHtml(n.cta)}</a>`;
    slot.hidden = false;
  }

  // Swipe a flipped card: right = Got it, left = Forgot (static/js/card_swipe.js).
  // Only if it's still the card that was swiped: a key pressed mid-swipe already answered it.
  if (window.CardSwipe && $("swipe-tint")) {
    new CardSwipe(cardEl, $("swipe-tint"), {
      canSwipe: () => (flipped && !busy ? current : null),
      onSwipe: (dir, card) => { if (card === current) rate(dir > 0 ? 3 : 1); },
      onTap: flip, // a finger flips on lifting; the click after it then does nothing (already flipped)
    });
  }
  cardEl.addEventListener("click", flip);
  ratingsEl.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-rating]");
    if (b) rate(Number(b.dataset.rating));
  });
  // Enter and Space on a focused button or link press it (Forgot, Got it, a note's Save, End).
  const pressesItself = (e) => (e.key === " " || e.key === "Enter") && e.target.closest && e.target.closest("button, a, summary, select");
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;
    if (e.target.closest && e.target.closest("dialog")) return; // e.g. the free trial's sign-up pop-up
    if (pressesItself(e)) return;
    if (e.key === " " || e.key === "Enter") { e.preventDefault(); flip(); }
    // 1 / ← = Forgot, 2 / → = Got it
    else if (e.key === "1" || e.key === "ArrowLeft") rate(1);
    else if (e.key === "2" || e.key === "ArrowRight") rate(3);
    else if ((e.key === "r" || e.key === "R") && !e.metaKey && !e.ctrlKey && !e.altKey) showReading();
  });
  window.addEventListener("pagehide", () => {
    // Leaving mid-session still records when they stopped.
    if (session && (current || pending.size)) source.leave(session);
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
    if ($("done-reading")) $("done-reading").hidden = true; // "otsukaresama" is for a finished session
    $("counter").textContent = "";
  }

  source
    .start()
    .then((data) => {
      session = data.session;
      queue = data.cards;
      initialCount = queue.length;
      if (newProgress) newProgress.start(queue);
      if (!queue.length) return data.finished ? finish() : showEmpty(EMPTY[mode]);
      next();
    })
    .catch((e) => showEmpty(e.message));
})();
