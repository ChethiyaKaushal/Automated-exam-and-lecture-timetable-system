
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
