// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");

const load = () => import("../tutor_calendar.js");
const NOW = new Date("2027-03-01T17:00:00Z");

test("a lesson can be dropped later today or after", async () => {
  const { canDrop } = await load();
  const later = { start: new Date("2027-03-02T18:00:00Z") };
  assert.strictEqual(canDrop(later, { end: new Date("2027-03-03T18:00:00Z") }, NOW), true);
});

test("a lesson can't be dropped into the past", async () => {
  const { canDrop } = await load();
  const past = { start: new Date("2027-02-28T18:00:00Z") };
  assert.strictEqual(canDrop(past, { end: new Date("2027-03-03T18:00:00Z") }, NOW), false);
});

test("a lesson that's over can't be dragged anywhere", async () => {
  const { canDrop } = await load();
  const later = { start: new Date("2027-03-02T18:00:00Z") };
  assert.strictEqual(canDrop(later, { end: new Date("2027-02-27T18:00:00Z") }, NOW), false);
});

test("the question names the lesson and its new time in the tutor's zone", async () => {
  const { moveQuestion } = await load();
  const event = { title: "Lesson: Aiko", start: new Date("2027-03-04T18:00:00Z") };
  const text = moveQuestion(event, "America/Los_Angeles");
  assert.match(text, /^Move Lesson: Aiko to .*4.*10:00.*\? They'll be emailed the new time\.$/);
});
