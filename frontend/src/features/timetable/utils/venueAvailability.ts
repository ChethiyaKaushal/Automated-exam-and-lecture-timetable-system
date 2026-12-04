import type {
  Venue,
  VenueTimeslot,
  VenueBooking,
} from "../venueApi";

export type VenueStatus =
  | "Available"
  | "Booked"
  | "Blocked"
  | "Disabled"
  | "Not eligible"
  | "Allocated"
  | "Partially allocated"
  | "Booking check pending";

type TimeRange = {
  date: string;
  startTime: string | null;
  endTime: string | null;
};

// Convert time into seconds
export function toSeconds(time: string): number {
  const [hours, minutes, seconds = 0] =
    time.split(":").map(Number);

  return hours * 3600 + minutes * 60 + seconds;
}

// Check whether two time ranges overlap
export function overlaps(
  first: TimeRange,
  second: TimeRange
): boolean {
  if (first.date !== second.date) {
    return false;
  }

  if (
    !first.startTime ||
    !first.endTime ||
    !second.startTime ||
    !second.endTime
  ) {
    return false;
  }

  return (
    toSeconds(first.startTime) <
      toSeconds(second.endTime) &&
    toSeconds(first.endTime) >
      toSeconds(second.startTime)
  );
}

// Calculate venue availability
export function calculateVenueStatus(
  venue: Venue,
  slot: VenueTimeslot | undefined,
  blocks: VenueTimeslot[],
  bookings: VenueBooking[] | undefined,
  allocatedCount: number
): VenueStatus {
  if (!venue.isAvailableForExams) {
    return "Disabled";
  }

  const capacity = venue.examCapacity ?? 0;

  if (capacity <= 0) {
    return "Not eligible";
  }

  if (!slot) {
    return "Booking check pending";
  }

  if (
    blocks.some(
      (block) =>
        block.timeslotId === slot.timeslotId ||
        overlaps(block, slot)
    )
  ) {
    return "Blocked";
  }

  if (!slot.startTime || !slot.endTime) {
    return "Booking check pending";
  }

  if (bookings === undefined) {
    return "Booking check pending";
  }

  if (
    bookings.some(
      (booking) =>
        booking.timeslotId === slot.timeslotId ||
        overlaps(booking, slot)
    )
  ) {
    return "Booked";
  }

  if (
    [...blocks, ...bookings].some(
      (record) =>
        record.date === slot.date &&
        (!record.startTime || !record.endTime)
    )
  ) {
    return "Booking check pending";
  }

  if (allocatedCount >= capacity) {
    return "Allocated";
  }

  if (allocatedCount > 0) {
    return "Partially allocated";
  }

  return "Available";
}
export function filterRelevantBookings(
  bookings: VenueBooking[] | undefined,
  alternativeDraftIds: number[]
): VenueBooking[] | undefined {

  if (bookings === undefined) {
    return undefined;
  }

  return bookings.filter(booking => {

    if (booking.timetableStatus === "ARCHIVED") {
      return false;
    }

    if (
      booking.timetableStatus === "DRAFT" &&
      alternativeDraftIds.includes(booking.timetableId)
    ) {
      return false;
    }

    return true;
  });
}