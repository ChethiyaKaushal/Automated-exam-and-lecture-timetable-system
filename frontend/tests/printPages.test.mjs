import test from "node:test";
import assert from "node:assert/strict";

import { HEADING_LINES, PAGE_LINES, printPages } from "../src/features/timetable/utils/printPages.ts";

const row = (id, date, session, lines = 1) => ({ date, session, lines, item: id });
const size = page => page.reduce((sum, item) => sum + item.lines, 0);

test("keeps every exam once, in order, and no page over the limit", () => {
  const rows = Array.from({ length: 150 }, (_, i) =>
    row(i, `day ${Math.floor(i / 9)}`, i % 9 < 4 ? "morning" : "afternoon", i % 9 === 0 ? 5 : 1));
  const pages = printPages(rows);

  assert.deepEqual(pages.flat().map(item => item.item), rows.map(item => item.item));
  pages.forEach((page, index) =>
    assert.ok(size(page) + (index === 0 ? HEADING_LINES : 0) <= PAGE_LINES, `page ${index + 1}`));
});

test("fills the pages evenly instead of leaving the last one nearly empty", () => {
  const rows = Array.from({ length: 90 }, (_, i) => row(i, `day ${i}`, "morning"));
  const sizes = printPages(rows).map((page, index) => size(page) + (index === 0 ? HEADING_LINES : 0));

  assert.equal(sizes.length, 3);
  assert.ok(Math.max(...sizes) - Math.min(...sizes) <= 2, String(sizes));
});

test("keeps the pages even when exams need different numbers of lines", () => {
  // 235 lines, like a real exam period: 7 pages of about 34 lines.
  const rows = Array.from({ length: 155 }, (_, i) => row(i, `day ${Math.floor(i / 8)}`, i % 8 < 4 ? "m" : "a", i % 8 === 3 ? 5 : 1));
  const sizes = printPages(rows).map((page, index) => size(page) + (index === 0 ? HEADING_LINES : 0));

  assert.ok(Math.max(...sizes) - Math.min(...sizes) <= 8, String(sizes));
});

test("ends a page with a day that ends close by", () => {
  const rows = Array.from({ length: 60 }, (_, i) => row(i, i < 28 ? "Monday" : "Tuesday", "morning"));
  assert.equal(printPages(rows)[0].length, 28);
});

test("one short timetable is one page, and no exams is no page", () => {
  assert.equal(printPages([row(1, "a", "m"), row(2, "a", "m", 5)]).length, 1);
  assert.deepEqual(printPages([]), []);
});
