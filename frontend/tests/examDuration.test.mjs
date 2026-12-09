import test from "node:test";
import assert from "node:assert/strict";

import {
  splitDuration,
  toTotalMinutes,
  isValidExamDuration,
  formatExamDuration,
} from "../src/features/timetable/utils/examDuration.ts";

// Test 1
test("converts 150 minutes into hours and minutes", () => {
  assert.deepEqual(splitDuration(150), {
    hours: 2,
    minutes: 30,
  });
});

// Test 2
test("converts 2 hours and 30 minutes into total minutes", () => {
  assert.equal(toTotalMinutes(2, 30), 150);
});

// Test 3
test("accepts minimum duration of 30 minutes", () => {
  assert.equal(isValidExamDuration(30), true);
});

// Test 4
test("accepts a two-hour exam", () => {
  assert.equal(isValidExamDuration(120), true);
});

// Test 5
test("accepts maximum duration of 270 minutes", () => {
  assert.equal(isValidExamDuration(270), true);
});

// Test 6
test("rejects zero duration", () => {
  assert.equal(isValidExamDuration(0), false);
});

// Test 7
test("rejects negative duration", () => {
  assert.equal(isValidExamDuration(-30), false);
});

// Test 8
test("rejects duration below minimum", () => {
  assert.equal(isValidExamDuration(15), false);
});

// Test 9
test("rejects duration above maximum", () => {
  assert.equal(isValidExamDuration(300), false);
});

// Test 10
test("accepts durations outside 30-minute intervals", () => {
  assert.equal(isValidExamDuration(45), true);
  assert.equal(isValidExamDuration(135), true);
});

// Test 10b
test("rejects an empty duration", () => {
  assert.equal(isValidExamDuration(null), false);
  assert.equal(isValidExamDuration(undefined), false);
});

// Test 11
test("rejects fractional duration", () => {
  assert.equal(isValidExamDuration(120.5), false);
});

// Test 12
test("rejects invalid numeric values", () => {
  assert.equal(isValidExamDuration(NaN), false);
  assert.equal(isValidExamDuration(Infinity), false);
});

// Test 13
test("formats exam duration correctly", () => {
  assert.equal(formatExamDuration(150), "2h 30m");
  assert.equal(formatExamDuration(180), "3h 0m");
  assert.equal(formatExamDuration(30), "0h 30m");
});

// Test 14
test("accepts every whole-minute duration from 30 to 270", () => {
  for (let duration = 30; duration <= 270; duration += 1) {
    assert.equal(isValidExamDuration(duration), true);
  }
});