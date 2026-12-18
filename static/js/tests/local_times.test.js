// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { friendlyZone } = require("../local_times.js");

const JAN = new Date("2027-01-15T12:00:00Z");

test("a zone reads as the browser names it, not its IANA id", () => {
  assert.strictEqual(friendlyZone("America/Los_Angeles", JAN, "en-US"), "Pacific Time");
  assert.strictEqual(friendlyZone("Asia/Tokyo", JAN, "en-US"), "Japan Standard Time");
});

test("the name doesn't change with daylight saving", () => {
  const july = new Date("2027-07-15T12:00:00Z");
  assert.strictEqual(friendlyZone("America/Los_Angeles", july, "en-US"), "Pacific Time");
});

test("a zone the browser only knows by offset falls back to its city", () => {
  assert.strictEqual(friendlyZone("Asia/Kathmandu", JAN, "en-US").includes("GMT+"), false);
});

test("an unknown zone falls back to its city, underscores as spaces", () => {
  assert.strictEqual(friendlyZone("Nowhere/Little_Town", JAN, "en-US"), "Little Town");
});

test("no zone, no name", () => {
  assert.strictEqual(friendlyZone("", JAN, "en-US"), "");
});
