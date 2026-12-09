import type { VenueDaySlot } from "@/features/timetable/venueApi";

export type DaySlotGroup = {
    status: VenueDaySlot["status"];
    start: string;
    end: string;
    slots: VenueDaySlot[];
};

// What makes two unavailable slots part of the same block: any admin
// block, or the same booked events for bookings.
function eventKey(slot: VenueDaySlot): string | null {
    if (slot.status === "BLOCKED") {
        return "BLOCKED";
    }

    if (slot.status === "BOOKED") {
        const ids = slot.events
            .map((e) => `${e.timetableId}-${e.eventId}`)
            .sort()
            .join(",");

        return `BOOKED|${ids}`;
    }

    return null;
}

// Group back-to-back unavailable slots of the same block, so they are shown
// as one period. Available slots stay one per group.
export function groupDaySlots(slots: VenueDaySlot[]): DaySlotGroup[] {
    const groups: DaySlotGroup[] = [];
    let lastKey: string | null = null;

    for (const slot of slots) {
        const key = eventKey(slot);
        const last = groups[groups.length - 1];

        if (key !== null && key === lastKey && last && last.end === slot.start) {
            last.slots.push(slot);
            last.end = slot.end;
        } else {
            groups.push({
                status: slot.status,
                start: slot.start,
                end: slot.end,
                slots: [slot],
            });
        }

        lastKey = key;
    }

    return groups;
}