const test = require("node:test");
const assert = require("node:assert/strict");
const { loadSource } = require("./helpers.cjs");

const { formatDate } = loadSource("src/lib/api.ts");

test("formatDate renders Taipei time with plain ASCII separators", () => {
  assert.equal(formatDate("2026-09-20T06:30:00Z", true), "09/20 14:30");
  assert.equal(formatDate("2026-09-20T06:30:00Z"), "2026/09/20");
  // Midnight stays 00, and the UTC date rolls over to the Taipei date.
  assert.equal(formatDate("2026-12-31T16:05:00Z", true), "01/01 00:05");
  assert.equal(formatDate("2026-12-31T16:05:00Z"), "2027/01/01");
});
