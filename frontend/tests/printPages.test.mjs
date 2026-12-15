import test from "node:test";
import assert from "node:assert/strict";

import { HEADING_ROWS, PAGE_ROWS, orderByVenue, printPages } from "../src/features/timetable/utils/printPages.ts";

const exam = (id, rows = 1) => ({ date: `day ${Math.floor(id / 8)}`, session: "morning", rows, item: id });
const size = (page, index) => page.reduce((sum, item) => sum + item.rows, 0) + (index === 0 ? HEADING_ROWS : 0);

test("keeps every exam once, in order, and no page over the limit", () => {
  const exams = Array.from({ length: 155 }, (_, i) => exam(i, i % 8 === 3 ? 5 : 1));
  const pages = printPages(exams);

  assert.deepEqual(pages.flat().map(item => item.item), exams.map(item => item.item));
  pages.forEach((page, index) => assert.ok(size(page, index) <= PAGE_ROWS, `page ${index + 1}`));
});

test("fills every page before the next one, so only the last page has free space", () => {
  const sizes = printPages(Array.from({ length: 80 }, (_, i) => exam(i))).map(size);

  assert.deepEqual(sizes, [PAGE_ROWS, PAGE_ROWS, 80 - (PAGE_ROWS - HEADING_ROWS) - PAGE_ROWS]);
});

test("moves an exam that does not fit to the next page as a whole", () => {
  const free = PAGE_ROWS - HEADING_ROWS;
  const pages = printPages([...Array.from({ length: free - 2 }, (_, i) => exam(i)), exam(99, 4)]);

  assert.deepEqual(pages.map(page => page.length), [free - 2, 1]);
});

test("puts split exams first, then the exams of each hall together", () => {
  const inHalls = (id, ...halls) => ({ id, venues: halls.map(venueName => ({ venueName })) });
  const session = [
    inHalls("CE5204", "NCC"), inHalls("CE7256", "DO2"), inHalls("EE5305", "NCC", "LT1"),
    inHalls("IS5222", "NCC"), inHalls("IS5302", "DO2"), inHalls("ME7212", "LR1"),
  ];

  assert.deepEqual(orderByVenue(session).map(exam => exam.id),
    ["EE5305", "CE7256", "IS5302", "ME7212", "CE5204", "IS5222"]);
  assert.deepEqual(orderByVenue([]), []);
});

test("one short timetable is one page, and no exams is no page", () => {
  assert.equal(printPages([exam(1), exam(2, 5)]).length, 1);
  assert.deepEqual(printPages([]), []);
});
