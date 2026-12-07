
import test from "node:test";
import assert from "node:assert/strict";

import { validateVenueForm } from
  "../src/features/timetable/utils/venueValidation.ts";

// Reusable valid test data
const validForm = {
  venueName: "LR 1",
  venueType: "LECTURE_HALL",
  lectureCapacity: "150",
  examCapacity: "75",
  priority: "1",
  isAvailableForExams: true,
};

// TC-VF-01
test("accepts valid venue details", () => {
  const errors = validateVenueForm(validForm);

  assert.deepEqual(errors, {});
});

// TC-VF-02
test("rejects an empty venue name", () => {
  const errors = validateVenueForm({
    ...validForm,
    venueName: "",
  });

  assert.ok(errors.venueName);
});

// TC-VF-03
test("rejects a whitespace-only venue name", () => {
  const errors = validateVenueForm({
    ...validForm,
    venueName: "   ",
  });

  assert.ok(errors.venueName);
});

// TC-VF-04
test("accepts a venue name with 255 characters", () => {
  const errors = validateVenueForm({
    ...validForm,
    venueName: "A".repeat(255),
  });

  assert.deepEqual(errors, {});
});

// TC-VF-05
test("rejects a venue name exceeding 255 characters", () => {
  const errors = validateVenueForm({
    ...validForm,
    venueName: "A".repeat(256),
  });

  assert.ok(errors.venueName);
});

// TC-VF-06
test("rejects empty lecture capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "",
  });

  assert.ok(errors.lectureCapacity);
});

// TC-VF-07
test("rejects negative lecture capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "-100",
  });

  assert.ok(errors.lectureCapacity);
});

// TC-VF-08
test("rejects fractional lecture capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "100.5",
  });

  assert.ok(errors.lectureCapacity);
});

// TC-VF-09
test("rejects non-numeric lecture capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "abc",
  });

  assert.ok(errors.lectureCapacity);
});

// TC-VF-10
test("accepts zero lecture capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "0",
  });

  assert.deepEqual(errors, {});
});

// TC-VF-11
test("accepts empty optional exam capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    examCapacity: "",
  });

  assert.deepEqual(errors, {});
});

// TC-VF-12
test("rejects negative exam capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    examCapacity: "-50",
  });

  assert.ok(errors.examCapacity);
});

// TC-VF-13
test("rejects fractional exam capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    examCapacity: "50.5",
  });

  assert.ok(errors.examCapacity);
});

// TC-VF-14
test("accepts zero exam capacity", () => {
  const errors = validateVenueForm({
    ...validForm,
    examCapacity: "0",
  });

  assert.deepEqual(errors, {});
});

// TC-VF-15
test("rejects empty priority", () => {
  const errors = validateVenueForm({
    ...validForm,
    priority: "",
  });

  assert.ok(errors.priority);
});

// TC-VF-16
test("rejects negative priority", () => {
  const errors = validateVenueForm({
    ...validForm,
    priority: "-1",
  });

  assert.ok(errors.priority);
});

// TC-VF-17
test("rejects fractional priority", () => {
  const errors = validateVenueForm({
    ...validForm,
    priority: "1.5",
  });

  assert.ok(errors.priority);
});

// TC-VF-18
test("accepts zero priority", () => {
  const errors = validateVenueForm({
    ...validForm,
    priority: "0",
  });

  assert.deepEqual(errors, {});
});

// TC-VF-19
test("accepts maximum Java integer value", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "2147483647",
    examCapacity: "2147483647",
    priority: "2147483647",
  });

  assert.deepEqual(errors, {});
});

// TC-VF-20
test("rejects values exceeding Java integer limit", () => {
  const errors = validateVenueForm({
    ...validForm,
    lectureCapacity: "2147483648",
    examCapacity: "2147483648",
    priority: "2147483648",
  });

  assert.ok(errors.lectureCapacity);
  assert.ok(errors.examCapacity);
  assert.ok(errors.priority);
});

// TC-VF-21
test("returns multiple validation errors", () => {
  const errors = validateVenueForm({
    ...validForm,
    venueName: "",
    lectureCapacity: "-100",
    examCapacity: "-50",
    priority: "-1",
  });

  assert.equal(Object.keys(errors).length, 4);

  assert.ok(errors.venueName);
  assert.ok(errors.lectureCapacity);
  assert.ok(errors.examCapacity);
  assert.ok(errors.priority);
});

// TC-VF-22
test("accepts a venue disabled for exams", () => {
  const errors = validateVenueForm({
    ...validForm,
    isAvailableForExams: false,
  });

  assert.deepEqual(errors, {});
});

// TC-VF-23
test("accepts all supported venue types", () => {
  const types = [
    "COMPUTER_CENTER",
    "LECTURE_HALL",
    "AUDITORIUM",
    "LECTURE_THEATRE",
    "DRAWING_OFFICE",
  ];

  for (const venueType of types) {
    const errors = validateVenueForm({
      ...validForm,
      venueType,
    });

    assert.deepEqual(errors, {});
  }
});
