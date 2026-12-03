import test from "node:test";
import assert from "node:assert/strict";

import {
  toSeconds,
  overlaps,
  calculateVenueStatus,
  filterRelevantBookings,
} from "../src/features/timetable/utils/venueAvailability.ts";

// Test fixtures
const venue = {
  venueId: 1,
  venueName: "Test Lecture Hall",
  venueType: "LECTURE_HALL",
  lectureCapacity: 150,
  examCapacity: 100,
  priority: 1,
  isAvailableForExams: true,
};

const slot = {
  timeslotId: 1,
  periodId: 1,
  date: "2026-12-18",
  startTime: "09:00:00",
  endTime: "09:30:00",
  timeslot: "09:00",
};

const booking = {
  ...slot,
  venueId: 1,
  eventId: 1,
  timetableId: 10,
  version: 1,
  timetableStatus: "DRAFT",
};

// Test 1: Time conversion
test("converts time into seconds", () => {
  assert.equal(toSeconds("09:30:00"), 34200);
  assert.equal(toSeconds("09:30"), 34200);
});

// Test 2: Overlapping timeslots
test("detects overlapping timeslots", () => {
  assert.equal(
    overlaps(slot, {
      ...slot,
      startTime: "09:15:00",
      endTime: "09:45:00",
    }),
    true
  );
});

// Test 3: Adjacent timeslots
test("adjacent timeslots do not overlap", () => {
  assert.equal(
    overlaps(slot, {
      ...slot,
      startTime: "09:30:00",
      endTime: "10:00:00",
    }),
    false
  );
});

// Test 4: Different dates
test("timeslots on different dates do not overlap", () => {
  assert.equal(
    overlaps(slot, {
      ...slot,
      date: "2026-12-21",
    }),
    false
  );
});

// Test 5: Disabled venue
test("disabled venue returns Disabled", () => {
  assert.equal(
    calculateVenueStatus(
      { ...venue, isAvailableForExams: false },
      slot,
      [],
      [],
      0
    ),
    "Disabled"
  );
});

// Test 6: Zero exam capacity
test("venue without exam capacity is not eligible", () => {
  assert.equal(
    calculateVenueStatus(
      { ...venue, examCapacity: 0 },
      slot,
      [],
      [],
      0
    ),
    "Not eligible"
  );
});

// Test 7: Available venue
test("free venue returns Available", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [], [], 0),
    "Available"
  );
});

// Test 8: Blocked venue
test("blocked timeslot returns Blocked", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [slot], [], 0),
    "Blocked"
  );
});

// Test 9: Overlapping administrative block
test("overlapping block returns Blocked", () => {
  const block = {
    ...slot,
    timeslotId: 99,
    startTime: "09:15:00",
    endTime: "09:45:00",
  };

  assert.equal(
    calculateVenueStatus(venue, slot, [block], [], 0),
    "Blocked"
  );
});

// Test 10: Existing booking
test("existing booking returns Booked", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [], [booking], 0),
    "Booked"
  );
});

// Test 11: Booking from another period
test("overlapping booking from another period is detected", () => {
  const otherBooking = {
    ...booking,
    timeslotId: 99,
    periodId: 2,
  };

  assert.equal(
    calculateVenueStatus(
      venue,
      slot,
      [],
      [otherBooking],
      0
    ),
    "Booked"
  );
});

// Test 12: Partial allocation
test("partially occupied venue returns Partially allocated", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [], [], 60),
    "Partially allocated"
  );
});

// Test 13: Full allocation
test("fully occupied venue returns Allocated", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [], [], 100),
    "Allocated"
  );
});

// Test 14: Booking data unavailable
test("missing booking data returns pending status", () => {
  assert.equal(
    calculateVenueStatus(venue, slot, [], undefined, 0),
    "Booking check pending"
  );
});

// Test 15: Missing timeslot
test("missing timeslot returns pending status", () => {
  assert.equal(
    calculateVenueStatus(venue, undefined, [], [], 0),
    "Booking check pending"
  );
});

// Test 16: Incomplete time information
test("incomplete booking times return pending status", () => {
  const incompleteBooking = {
    ...booking,
    timeslotId: 99,
    startTime: null,
  };

  assert.equal(
    calculateVenueStatus(
      venue,
      slot,
      [],
      [incompleteBooking],
      0
    ),
    "Booking check pending"
  );
});

// Test 17: Archived timetable
test("archived bookings are excluded", () => {
  const archived = {
    ...booking,
    timetableStatus: "ARCHIVED",
  };

  assert.deepEqual(
    filterRelevantBookings([archived], []),
    []
  );
});

// Test 18: Alternative draft
test("alternative draft bookings are excluded", () => {
  assert.deepEqual(
    filterRelevantBookings([booking], [10]),
    []
  );
});

// Test 19: Other timetable draft
test("unrelated draft bookings are retained", () => {
  assert.deepEqual(
    filterRelevantBookings([booking], [20]),
    [booking]
  );
});

// Test 20: Published timetable
test("published bookings are retained", () => {
  const published = {
    ...booking,
    timetableStatus: "PUBLISHED",
  };

  assert.deepEqual(
    filterRelevantBookings([published], [10]),
    [published]
  );
});

// Test 21: Missing booking data
test("undefined bookings remain undefined", () => {
  assert.equal(
    filterRelevantBookings(undefined, []),
    undefined
  );
});

// Test 22: Block takes precedence over allocation
test("administrative block takes precedence over allocation", () => {
  assert.equal(
    calculateVenueStatus(
      venue,
      slot,
      [slot],
      [],
      100
    ),
    "Blocked"
  );
});