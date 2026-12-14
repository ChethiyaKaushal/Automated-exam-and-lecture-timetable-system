import test from "node:test";
import assert from "node:assert/strict";

import { examHeading } from "../src/features/timetable/utils/examHeading.ts";

test("lists each semester once, in order, with the batches and the month", () => {
  assert.equal(
    examHeading(["3 (2025/2026)", "1 (2025/2026)", "Semester 1", "7"], " 27,25,23 ", "2026-03-23"),
    "End - Semester 1,3,7 (27,25,23 Batches) Examination in Engineering – March 2026",
  );
});

test("leaves the batches out when they are not given", () => {
  assert.equal(examHeading(["1"], "  ", "2026-12-01"), "End - Semester 1 Examination in Engineering – December 2026");
});
