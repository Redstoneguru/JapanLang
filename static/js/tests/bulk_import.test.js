// Run with: node --test static/js/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert");
const { parseBulkLine } = require("../bulk_import.js");

test("tabs give front, reading and meaning", () => {
  assert.deepStrictEqual(parseBulkLine("食べる\tたべる\tto eat, to have a meal"),
    { front: "食べる", reading: "たべる", back: "to eat, to have a meal" });
});

test("commas take a kana reading", () => {
  assert.deepStrictEqual(parseBulkLine("食べる, たべる, to eat"), { front: "食べる", reading: "たべる", back: "to eat" });
});

test("commas keep a meaning with commas whole", () => {
  assert.deepStrictEqual(parseBulkLine("食べる, to eat, to have a meal"), { front: "食べる", back: "to eat, to have a meal" });
});

test("two parts make front and meaning", () => {
  assert.deepStrictEqual(parseBulkLine("猫, cat"), { front: "猫", back: "cat" });
});

test("blank or one-part lines are skipped", () => {
  assert.strictEqual(parseBulkLine("   "), null);
  assert.strictEqual(parseBulkLine("just one thing"), null);
});
