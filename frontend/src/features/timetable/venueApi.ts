
export type Venue = {
  venueId: number;
  venueName: string;
  venueType: string;
  lectureCapacity: number;
  examCapacity: number | null;
  priority: number;
  isAvailableForExams: boolean;
};

export type VenueTimeslot = {
  timeslotId: number;
  periodId: number;
  date: string;
  startTime: string | null;
  endTime: string | null;
  timeslot: string;
};

export type VenueBooking = {
  venueId: number;
  timeslotId: number;
  periodId: number;
  eventId: number;
  date: string;
  startTime: string | null;
  endTime: string | null;
  timetableId: number;
  version: number;
  timetableStatus: string;
};

async function getData<T>(
  path: string,
  signal?: AbortSignal
): Promise<T> {
  const response = await fetch(`/api/venues${path}`, {
    method: "GET",
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(
      `Venue API request failed: ${response.status}`
    );
  }

  return response.json() as Promise<T>;
}

export const venueApi = {
  list: (signal?: AbortSignal) =>
    getData<Venue[]>("", signal),

  timeslots: (signal?: AbortSignal) =>
    getData<VenueTimeslot[]>("/timeslots", signal),

  blocks: (venueId: number, signal?: AbortSignal) =>
    getData<VenueTimeslot[]>(
      `/${venueId}/blocks`,
      signal
    ),

  bookings: (venueId: number, signal?: AbortSignal) =>
    getData<VenueBooking[]>(
      `/${venueId}/bookings`,
      signal
    ),
};

export type VenueDayEvent = {
  eventId: number;
  eventType: string;
  moduleCode: string;
  moduleName: string;
  timetableId: number;
  version: number;
  timetableStatus: string;
};

export type VenueDaySlot = {
  slotId: number;
  start: string;
  end: string;
  status: "AVAILABLE" | "BLOCKED" | "BOOKED";
  events: VenueDayEvent[];
};

export type VenueDay = {
  date: string;
  holiday: string | null;
  slots: VenueDaySlot[];
};

export type VenueHoliday = {
  date: string;
  name: string;
};

export const venueDayApi = {
  day: (venueId: number, date: string, signal?: AbortSignal) =>
    getData<VenueDay>(
      `/${venueId}/day?date=${date}`,
      signal
    ),

  dates: (from: string, to: string, signal?: AbortSignal) =>
    getData<string[]>(
      `/dates?from=${from}&to=${to}`,
      signal
    ),

  holidays: async (
    from: string,
    to: string,
    signal?: AbortSignal
  ): Promise<VenueHoliday[]> => {
    const response = await fetch(
      `/api/holidays?from=${from}&to=${to}`,
      { cache: "no-store", signal }
    );

    if (!response.ok) {
      throw new Error("Failed to load holidays.");
    }

    return response.json();
  },
};
