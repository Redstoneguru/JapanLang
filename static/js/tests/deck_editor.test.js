// Run with: node --test static/js/tests/*.test.js
// The deck editor (deck_editor.js) on a fake DOM, with a fake API.
const test = require("node:test");
const assert = require("node:assert");
const { FakeDocument, browserContext, runScript, flush } = require("./fake_dom.js");

const FIELDS = ["front", "reading", "back", "notes"];

function editorPage(doc) {
  const row = doc.create("div", { className: "card-row" }, [
    ...FIELDS.map((f) => doc.create("input", { className: f })), doc.create("button", { className: "remove" }),
  ]);
  const tpl = doc.create("template", { id: "row-tpl", content: doc.create("div", {}, [row]) });
  const ids = ["rows", "save-status", "add-row", "save", "bulk-add"];
  doc.body.append(tpl, ...ids.map((id) => doc.create("div", { id })));
  doc.body.append(...["deck-title", "deck-description"].map((id) => doc.create("input", { id })), doc.create("textarea", { id: "bulk" }));
}

// The server: GET gives the deck's cards; PUT saves them and hands back ids (slowly if asked).
function fakeApi(cards = [], { slow = false, fail = null } = {}) {
  const calls = [], waiting = [];
  let nextId = 100;
  const saved = (body) => body.map((c) => ({ ...c, id: c.id || nextId++ }));
  const reply = (value) => (slow ? new Promise((resolve) => waiting.push(() => resolve(value))) : Promise.resolve(value));
  return {
    calls, waiting,
    get: (url) => { calls.push(["GET", url]); return Promise.resolve(cards); },
    patch: (url, body) => { calls.push(["PATCH", url, body]); return fail ? Promise.reject(fail) : Promise.resolve({}); },
    put: (url, body) => { calls.push(["PUT", url, body]); return reply(saved(body)); },
  };
}

async function open(api) {
  const doc = new FakeDocument();
  editorPage(doc);
  const ctx = browserContext(doc, { api, DECK_ID: 9 });
  runScript(ctx, "bulk_import.js");
  runScript(ctx, "deck_editor.js");
  await flush();
  const $ = (id) => doc.getElementById(id);
  const rows = () => $("rows").children;
  const fill = (row, values) => Object.entries(values).forEach(([f, v]) => { row.querySelector("." + f).value = v; row.dispatch("input"); });
  const save = async () => { $("save").click(); await flush(); await flush(); };
  return { doc, ctx, $, rows, fill, save, status: () => $("save-status").textContent };
}

const puts = (api) => api.calls.filter((c) => c[0] === "PUT");
const plain = (x) => JSON.parse(JSON.stringify(x)); // objects made inside the page's vm realm

test("the deck's cards load, with an empty row to add the next", async () => {
  const page = await open(fakeApi([{ id: 1, front: "猫", reading: "ねこ", back: "cat", notes: "" }]));
  assert.strictEqual(page.rows().length, 2);
  assert.strictEqual(page.rows()[0].querySelector(".front").value, "猫");
  assert.strictEqual(page.rows()[0].dataset.id, 1);
  assert.strictEqual(page.rows()[1].querySelector(".front").value, "");
});

test("an empty deck starts with one row, focused", async () => {
  const page = await open(fakeApi([]));
  assert.strictEqual(page.rows().length, 1);
  assert.strictEqual(page.doc.activeElement, page.rows()[0].querySelector(".front"));
});

test("saving sends the title, then every filled row, trimmed, with ids for existing cards", async () => {
  const api = fakeApi([{ id: 1, front: "猫", reading: "", back: "cat", notes: "" }]);
  const page = await open(api);
  page.$("deck-title").value = "  Animals ";
  page.fill(page.rows()[1], { front: " 犬 ", back: " dog " });
  await page.save();
  assert.deepStrictEqual(plain(api.calls[1]), ["PATCH", "/api/decks/9/", { title: "Animals", description: "" }]);
  assert.deepStrictEqual(plain(puts(api)[0][2]), [
    { front: "猫", reading: "", back: "cat", notes: "", id: 1 },
    { front: "犬", reading: "", back: "dog", notes: "" },
  ]);
  assert.strictEqual(page.status(), "Saved 2 cards ✓");
  assert.strictEqual(page.rows()[1].dataset.id, 100); // the new card now has its id
});

test("a blank title saves as Untitled deck", async () => {
  const api = fakeApi([]);
  const page = await open(api);
  await page.save();
  assert.strictEqual(api.calls[1][2].title, "Untitled deck");
});

test("a row with only a front or only a meaning isn't saved", async () => {
  const api = fakeApi([]);
  const page = await open(api);
  page.fill(page.rows()[0], { front: "犬" });
  await page.save();
  assert.strictEqual(page.status(), "Every card needs a front and a meaning.");
  assert.strictEqual(puts(api).length, 0);
});

test("removing a row leaves it out of the save", async () => {
  const api = fakeApi([{ id: 1, front: "猫", reading: "", back: "cat", notes: "" }, { id: 2, front: "犬", reading: "", back: "dog", notes: "" }]);
  const page = await open(api);
  page.rows()[0].querySelector(".remove").click();
  assert.strictEqual(page.status(), "Unsaved changes");
  await page.save();
  assert.deepStrictEqual(plain(puts(api)[0][2].map((c) => c.id)), [2]);
});

test("Enter in the last meaning adds a row; in an earlier one it moves down", async () => {
  const page = await open(fakeApi([{ id: 1, front: "猫", reading: "", back: "cat", notes: "" }]));
  const enter = (row) => row.querySelector(".back").dispatch("keydown", { key: "Enter" });
  enter(page.rows()[1]);
  assert.strictEqual(page.rows().length, 3);
  enter(page.rows()[0]);
  assert.strictEqual(page.doc.activeElement, page.rows()[1].querySelector(".front"));
});

test("a second save while the first is still going doesn't send the cards twice", async () => {
  const api = fakeApi([], { slow: true });
  const page = await open(api);
  page.fill(page.rows()[0], { front: "犬", back: "dog" });
  page.$("save").click();
  await flush();
  page.doc.key("s", page.doc.body, { metaKey: true }); // Cmd+S, or a double click
  await flush();
  assert.strictEqual(puts(api).length, 1);
  api.waiting.forEach((done) => done());
  await flush();
  assert.strictEqual(page.status(), "Saved 1 card ✓");
});

test("after a save finishes, saving again works", async () => {
  const api = fakeApi([]);
  const page = await open(api);
  page.fill(page.rows()[0], { front: "犬", back: "dog" });
  await page.save();
  await page.save();
  assert.strictEqual(puts(api).length, 2);
  assert.strictEqual(puts(api)[1][2][0].id, 100); // the second save updates, not duplicates
});

test("save errors read as plain sentences", async () => {
  const cases = [
    [{}, /no connection/], [{ status: 403 }, /logged out/], [{ status: 500 }, /our side/],
    [{ status: 400, data: { detail: "A deck can hold up to 2000 cards." } }, /up to 2000 cards/],
    [{ status: 400, data: { title: ["too long"] } }, /very long/],
  ];
  for (const [fail, words] of cases) {
    const page = await open(fakeApi([], { fail }));
    await page.save();
    assert.match(page.status(), words);
  }
});

test("a failed save can be tried again", async () => {
  const api = fakeApi([], { fail: {} });
  const page = await open(api);
  await page.save();
  await page.save();
  assert.strictEqual(api.calls.filter((c) => c[0] === "PATCH").length, 2);
});

test("bulk import adds a row per card line, after the existing cards", async () => {
  const page = await open(fakeApi([{ id: 1, front: "猫", reading: "", back: "cat", notes: "" }]));
  page.$("bulk").value = "食べる\tたべる\tto eat\n\nnot a card\n犬, dog";
  page.$("bulk-add").click();
  const fronts = page.rows().map((r) => r.querySelector(".front").value);
  assert.deepStrictEqual(fronts, ["猫", "食べる", "犬", ""]);
  assert.strictEqual(page.status(), "Added 2 cards — remember to save.");
  assert.strictEqual(page.$("bulk").value, "");
});

test("leaving with unsaved changes asks first; after saving it doesn't", async () => {
  const page = await open(fakeApi([]));
  const leave = () => page.ctx.fire("beforeunload", { asked: false, preventDefault() { this.asked = true; } }).asked;
  assert.strictEqual(leave(), false);
  page.fill(page.rows()[0], { front: "犬", back: "dog" });
  assert.strictEqual(leave(), true);
  await page.save();
  assert.strictEqual(leave(), false);
});
