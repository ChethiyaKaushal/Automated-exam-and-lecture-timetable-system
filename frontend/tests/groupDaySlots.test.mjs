import test from "node:test";
import assert from "node:assert/strict";

import { groupDaySlots } from
        "../src/features/venues/utils/groupDaySlots.ts";

let id = 0;
const slot = (start, end, status, extra = {}) => ({
    slotId: ++id, start, end, status, events: [], ...extra,
});
const blocked = (start, end) => slot(start, end, "BLOCKED");
const booked = (start, end, eventId) =>
    slot(start, end, "BOOKED", {
        events: [{ eventId, eventType: "EXAM", moduleCode: "CS1", moduleName: "M",
            timetableId: 1, version: 1, timetableStatus: "DRAFT" }],
    });
const shape = (groups) =>
    groups.map((g) => [g.status, g.start, g.end, g.slots.length]);

test("merges consecutive blocked slots into one block", () => {
    const groups = groupDaySlots([
        slot("08:30", "09:00", "AVAILABLE"),
        blocked("09:00", "09:30"),
        blocked("09:30", "10:00"),
        blocked("10:00", "10:30"),
        slot("10:30", "11:00", "AVAILABLE"),
    ]);

    assert.deepEqual(shape(groups), [
        ["AVAILABLE", "08:30", "09:00", 1],
        ["BLOCKED", "09:00", "10:30", 3],
        ["AVAILABLE", "10:30", "11:00", 1],
    ]);
});

test("starts a new block when a booked event changes", () => {
    const groups = groupDaySlots([
        blocked("09:00", "09:30"),
        blocked("09:30", "10:00"),
        booked("10:00", "10:30", 7),
        booked("10:30", "11:00", 7),
        booked("11:00", "11:30", 8),
    ]);

    assert.deepEqual(shape(groups), [
        ["BLOCKED", "09:00", "10:00", 2],
        ["BOOKED", "10:00", "11:00", 2],
        ["BOOKED", "11:00", "11:30", 1],
    ]);
});

test("keeps available slots and gaps separate", () => {
    const groups = groupDaySlots([
        slot("06:00", "06:30", "AVAILABLE"),
        slot("06:30", "07:00", "AVAILABLE"),
        blocked("07:00", "07:30"),
        blocked("08:00", "08:30"),
    ]);

    assert.equal(groups.length, 4);
});