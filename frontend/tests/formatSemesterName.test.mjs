import test from "node:test";
import assert from "node:assert/strict";

import { formatSemesterName } from "../src/features/timetable/utils/formatSemesterName.ts";

test("adds the word Semester to a number", () => {
  assert.equal(formatSemesterName("1"), "Semester 1");
});

test("leaves out the academic year the backend adds", () => {
  assert.equal(formatSemesterName("1 (2025/2026)"), "Semester 1");
  assert.equal(formatSemesterName("Semester 7 (2025/2026)"), "Semester 7");
});

test("keeps a name that already says Semester", () => {
  assert.equal(formatSemesterName("Semester 3"), "Semester 3");
});
