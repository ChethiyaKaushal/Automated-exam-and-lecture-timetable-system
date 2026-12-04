"use client";

import { useEffect, useState } from "react";
import type {
  Timeslot,
  ScheduledExam
} from "@/features/timetable/types";

import { venueApi } from "../venueApi";
import type { Venue, VenueTimeslot, VenueBooking } from "../venueApi";
import { calculateVenueStatus, overlaps, filterRelevantBookings } from "../utils/venueAvailability";
import type { VenueStatus } from "../utils/venueAvailability";

const WEEKDAYS = [
  "Mon", "Tue", "Wed", "Thu",
  "Fri", "Sat", "Sun"
];

type CalendarProps = {
  slots: Timeslot[];
  exams: ScheduledExam[];
  alternativeDraftIds: number[];
};

function statusStyle(status: VenueStatus) {

  switch (status) {

    case "Available":
      return "bg-green-100 text-green-800";

    case "Booked":
    case "Blocked":
      return "bg-red-100 text-red-800";

    case "Allocated":
      return "bg-blue-100 text-blue-800";

    case "Partially allocated":
      return "bg-orange-100 text-orange-800";

    case "Disabled":
    case "Not eligible":
      return "bg-gray-200 text-gray-700";

    default:
      return "bg-amber-100 text-amber-800";
  }
}

export default function ExamAvailabilityCalendar({
  slots,
  exams,
  alternativeDraftIds
}: CalendarProps) {

  const today = new Date();

  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth());

  const [selectedDate, setSelectedDate] = useState("");
  const [selectedSlot, setSelectedSlot] = useState("");

  const [venues, setVenues] = useState<Venue[]>([]);

  const [blockedSlots, setBlockedSlots] = useState<
    Record<number, VenueTimeslot[]>
  >({});

  const [bookings, setBookings] = useState<Record<number, VenueBooking[]>>({});

  const [allSlots, setAllSlots] = useState<VenueTimeslot[]>([]);

  const [venueFilter, setVenueFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [search, setSearch] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  // Load database venues and timeslots

  useEffect(() => {

    const controller = new AbortController();

    async function loadData() {

      setLoading(true);
      setError("");

      try {

        const [venueData, timeslotData] = await Promise.all([
          venueApi.list(controller.signal),
          venueApi.timeslots(controller.signal),
        ]);

        const entries = await Promise.all(
          venueData.map(async venue => {
            const [blocks, savedBookings] = await Promise.all([
              venueApi.blocks(venue.venueId, controller.signal),
              venueApi.bookings(venue.venueId, controller.signal),
            ]);
            return { id: venue.venueId, blocks, savedBookings };
          })
        );

        if (controller.signal.aborted) return;

        setVenues(venueData);
        setAllSlots(timeslotData);
        setBlockedSlots(Object.fromEntries(entries.map(entry => [entry.id, entry.blocks])));
        setBookings(Object.fromEntries(entries.map(entry => [entry.id, entry.savedBookings])));

      } catch (err) {

        if (controller.signal.aborted) return;

        setVenues([]);
        setAllSlots([]);
        setBlockedSlots({});
        setBookings({});

        setError(
          err instanceof Error
            ? err.message
            : "Unable to load venue details."
        );

      } finally {

        if (!controller.signal.aborted) {
          setLoading(false);
        }

      }
    }

    void loadData();

    return () => controller.abort();

  }, [refreshKey]);

  // Calendar calculations

  const daysInMonth = new Date(
    year, month + 1, 0
  ).getDate();

  const firstDay = (
    new Date(year, month, 1).getDay() + 6
  ) % 7;

  const monthName = new Date(
    year, month, 1
  ).toLocaleDateString("en-US", {
    month: "long",
    year: "numeric"
  });

  const dailySlots = slots
    .filter(slot => slot.date === selectedDate)
    .sort((a, b) => a.time.localeCompare(b.time));

  const dailyExams = exams
    .filter(exam => exam.date === selectedDate)
    .sort((a, b) =>
      a.startTime.localeCompare(b.startTime)
    );

  const currentSlot = allSlots.find(
    slot => slot.timeslotId === Number(selectedSlot)
  );

  const venueTypes = Array.from(
    new Set(venues.map(venue => venue.venueType))
  ).sort();

  function formatDate(day: number) {

    return `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;

  }

  function changeMonth(direction: number) {

    const next = new Date(
      year, month + direction, 1
    );

    setYear(next.getFullYear());
    setMonth(next.getMonth());

    setSelectedDate("");
    setSelectedSlot("");
  }

  function selectDate(date: string) {

    setSelectedDate(date);
    setSelectedSlot("");

  }

  // Check overlapping exams in the current timetable

  function getAllocatedExams(venueId: number) {

    if (!currentSlot?.startTime || !currentSlot.endTime) {
      return [];
    }

    return dailyExams.filter(exam =>
      overlaps(exam, currentSlot) &&
      exam.venues.some(venue => venue.venueId === venueId)
    );
  }

  // Calculate allocated student count

  function getAllocatedCount(venueId: number) {

    return getAllocatedExams(venueId).reduce(
      (total, exam) => {

        const allocation = exam.venues.find(
          venue => venue.venueId === venueId
        );

        return total + (allocation?.allocatedCount ?? 0);

      }, 0
    );
  }

  // Determine venue status

  function getVenueStatus(venue: Venue): VenueStatus {

    const status = calculateVenueStatus(
      venue,
      currentSlot,
      blockedSlots[venue.venueId] ?? [],
      filterRelevantBookings(bookings[venue.venueId], alternativeDraftIds),
      getAllocatedCount(venue.venueId)
    );
    // A current exam with zero assigned students still occupies the venue.
    if (status === "Available" && getAllocatedExams(venue.venueId).length > 0) {
      return "Partially allocated";
    }
    return status;
  }

  // Apply filters

  const filteredVenues = venues.filter(venue => {

    const matchesType =
      venueFilter === "ALL" ||
      venue.venueType === venueFilter;

    const matchesStatus =
      statusFilter === "ALL" ||
      getVenueStatus(venue) === statusFilter;

    const matchesSearch =
      venue.venueName.toLowerCase().includes(
        search.toLowerCase()
      );

    return matchesType && matchesStatus && matchesSearch;

  });

  return (

    <section className="space-y-5 rounded-2xl border border-[#ebdcb9] bg-white p-5 text-[#4b2a0a] sm:p-6">

      <div className="flex flex-wrap items-center justify-between gap-3">

        <h2 className="text-xl font-bold">
          Exam Availability Calendar
        </h2>

        <button
          type="button"
          disabled={loading}
          onClick={() => setRefreshKey(value => value + 1)}
          className="rounded-xl border border-[#d9c59f] px-4 py-2 text-sm font-semibold disabled:opacity-50"
        >
          Refresh venue data
        </button>

      </div>

      {/* Month navigation */}

      <div className="flex items-center justify-between gap-2">

        <button
          type="button"
          onClick={() => changeMonth(-1)}
          className="rounded-xl border border-[#d9c59f] px-4 py-2 text-sm hover:bg-[#fbf7ee]"
        >
          Previous
        </button>

        <h3 className="text-center text-lg font-bold">
          {monthName}
        </h3>

        <button
          type="button"
          onClick={() => changeMonth(1)}
          className="rounded-xl border border-[#d9c59f] px-4 py-2 text-sm hover:bg-[#fbf7ee]"
        >
          Next
        </button>

      </div>

      {/* Monthly calendar */}

      <div className="grid grid-cols-7 gap-1 sm:gap-2">

        {WEEKDAYS.map(day => (

          <div
            key={day}
            className="py-2 text-center text-xs font-semibold sm:text-sm"
          >
            {day}
          </div>

        ))}

        {Array.from({ length: firstDay }).map(
          (_, index) => (
            <div key={`empty-${index}`} />
          )
        )}

        {Array.from(
          { length: daysInMonth },
          (_, index) => index + 1
        ).map(day => {

          const date = formatDate(day);
          const isSelected = selectedDate === date;

          const slotCount = slots.filter(
            slot => slot.date === date
          ).length;

          const examCount = exams.filter(
            exam => exam.date === date
          ).length;

          const weekday = new Date(
            year, month, day
          ).getDay();

          const isWeekend =
            weekday === 0 || weekday === 6;

          return (

            <button
              type="button"
              key={date}
              aria-pressed={isSelected}
              onClick={() => selectDate(date)}
              className={`min-h-20 rounded-lg border p-1 text-left transition sm:min-h-24 sm:p-2 ${
                isSelected
                  ? "border-[#4b2a0a] bg-[#4b2a0a] text-white"
                  : examCount > 0
                  ? "border-blue-200 bg-blue-50"
                  : slotCount > 0
                  ? "border-green-200 bg-green-50"
                  : isWeekend
                  ? "border-gray-200 bg-gray-100"
                  : "border-[#ebdcb9] bg-white hover:bg-[#fbf7ee]"
              }`}
            >

              <span className="font-semibold">
                {day}
              </span>

              {slotCount > 0 && (
                <div className="mt-1 text-xs">
                  {slotCount} slots
                </div>
              )}

              {examCount > 0 && (
                <div className="mt-1 text-xs font-semibold">
                  {examCount} exams
                </div>
              )}

            </button>

          );
        })}

      </div>

      {/* Legend */}

      <div className="flex flex-wrap gap-4 text-xs">

        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded bg-green-200" />
          Configured exam dates
        </span>

        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded bg-blue-200" />
          Scheduled exams
        </span>

        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded bg-gray-200" />
          Weekend
        </span>

      </div>

      {loading && (
        <p role="status" className="text-sm">
          Loading venue details...
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-lg bg-red-50 p-3 text-sm text-red-800"
        >
          {error}
        </p>
      )}

      {/* Selected date details */}

      <div className="space-y-4 rounded-xl border border-[#ebdcb9] bg-[#fbf7ee] p-4">

        <h3 className="font-bold">
          Selected Date Details
        </h3>

        {!selectedDate ? (

          <p className="text-sm text-gray-500">
            Select a date to view details.
          </p>

        ) : (

          <>

            <p className="font-semibold">
              Date: {selectedDate}
            </p>

            <div className="grid grid-cols-2 gap-3">

              <div className="rounded-xl border bg-white p-3">

                <p className="text-xs">
                  Configured timeslots
                </p>

                <p className="text-2xl font-bold">
                  {dailySlots.length}
                </p>

              </div>

              <div className="rounded-xl border bg-white p-3">

                <p className="text-xs">
                  Scheduled exams in current timetable
                </p>

                <p className="text-2xl font-bold">
                  {dailyExams.length}
                </p>

              </div>

            </div>

            {/* Multi-hall exam display */}

            <h3 className="font-bold">
              Scheduled Exams
            </h3>

            {dailyExams.length === 0 ? (

              <p className="text-sm text-gray-500">
                No exams shown in the current timetable
                for this date.
              </p>

            ) : (

              <div className="space-y-3">

                {dailyExams.map(exam => (

                  <div
                    key={exam.requirementId}
                    className="rounded-xl border border-blue-200 bg-white p-4"
                  >

                    <h4 className="font-bold">
                      {exam.moduleCode} — {exam.moduleName}
                    </h4>

                    <p className="mt-1 text-sm">
                      {exam.startTime} – {exam.endTime}
                    </p>

                    <p className="text-sm">
                      Duration: {exam.durationMinutes} minutes
                    </p>

                    <p className="text-sm">
                      Students: {exam.studentCount}
                    </p>

                    <p className="mt-3 text-sm font-semibold">
                      Allocated venues ({exam.venues.length})
                    </p>

                    <div className="mt-2 flex flex-wrap gap-2">

                      {exam.venues.map(venue => (

                        <div
                          key={venue.venueId}
                          className="rounded-lg bg-blue-50 px-3 py-2 text-xs text-blue-900"
                        >

                          <strong>{venue.venueName}</strong>

                          <p>
                            {venue.allocatedCount} / {venue.examCapacity} seats
                          </p>

                        </div>

                      ))}

                    </div>

                  </div>

                ))}

              </div>

            )}

            {/* Timeslot selection */}

            {dailySlots.length === 0 ? (

              <p className="rounded-lg bg-gray-100 p-3 text-sm text-gray-600">
                No configured exam timeslots for this date.
              </p>

            ) : (

              <label className="block text-sm font-semibold">

                Select Timeslot

                <select
                  value={selectedSlot}
                  onChange={event =>
                    setSelectedSlot(event.target.value)
                  }
                  className="mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-3"
                >

                  <option value="">
                    Choose a timeslot
                  </option>

                  {dailySlots.map(slot => (

                    <option key={slot.id} value={slot.id}>
                      {slot.time}
                    </option>

                  ))}

                </select>

              </label>

            )}

            {/* Venue availability */}

            {selectedSlot && !loading && !error && (

              <div className="space-y-4">

                <h3 className="font-bold">
                  Venue Availability Details
                </h3>

                <p className="text-sm">
                  {currentSlot?.startTime ?? "Unknown start"}
                  {" – "}
                  {currentSlot?.endTime ?? "Unknown end"}
                </p>

                {(!currentSlot?.startTime || !currentSlot.endTime) && (
                  <p role="alert" className="text-sm text-red-800">
                    Timeslot boundaries are missing.
                    Allocation overlap cannot be checked.
                  </p>
                )}

                {/* Search and filters */}

                <div className="grid gap-3 md:grid-cols-3">

                  <label className="text-sm font-semibold">

                    Search Venue

                    <input
                      value={search}
                      onChange={event =>
                        setSearch(event.target.value)
                      }
                      placeholder="Enter venue name"
                      className="mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2"
                    />

                  </label>

                  <label className="text-sm font-semibold">

                    Venue Type

                    <select
                      value={venueFilter}
                      onChange={event =>
                        setVenueFilter(event.target.value)
                      }
                      className="mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2"
                    >

                      <option value="ALL">
                        All venue types
                      </option>

                      {venueTypes.map(type => (

                        <option key={type} value={type}>
                          {type.replaceAll("_", " ")}
                        </option>

                      ))}

                    </select>

                  </label>

                  <label className="text-sm font-semibold">

                    Status

                    <select
                      value={statusFilter}
                      onChange={event =>
                        setStatusFilter(event.target.value)
                      }
                      className="mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2"
                    >

                      <option value="ALL">All statuses</option>
                      <option value="Available">Available</option>
                      <option value="Booked">Booked</option>
                      <option value="Booking check pending">
                        Booking check pending
                      </option>
                      <option value="Allocated">Allocated</option>
                      <option value="Partially allocated">
                        Partially allocated
                      </option>
                      <option value="Blocked">Blocked</option>
                      <option value="Disabled">Disabled</option>
                      <option value="Not eligible">Not eligible</option>

                    </select>

                  </label>

                </div>

                <p className="text-sm">
                  Matching venues: {filteredVenues.length}
                </p>

                {/* Venue table */}

                <div className="overflow-x-auto rounded-xl border border-[#ebdcb9]">

                  <table className="w-full text-left text-sm">

                    <thead className="bg-[#4b2a0a] text-white">

                      <tr>
                        <th className="p-3">Venue</th>
                        <th className="p-3">Type</th>
                        <th className="p-3">Lecture Capacity</th>
                        <th className="p-3">Exam Capacity</th>
                        <th className="p-3">Current Allocation</th>
                        <th className="p-3">Unassigned Seats*</th>
                        <th className="p-3">Status</th>
                      </tr>

                    </thead>

                    <tbody>

                      {filteredVenues.map(venue => {

                        const status = getVenueStatus(venue);

                        const allocated = getAllocatedCount(
                          venue.venueId
                        );

                        const allocatedExams = getAllocatedExams(
                          venue.venueId
                        );

                        const remaining = Math.max(
                          0,
                          (venue.examCapacity ?? 0) - allocated
                        );

                        const canCheckOverlap = Boolean(
                          currentSlot?.startTime &&
                          currentSlot.endTime
                        );

                        const showRemaining =
                          canCheckOverlap &&
                          venue.examCapacity !== null &&
                          venue.examCapacity > 0 &&
                          status !== "Booked" &&
                          status !== "Booking check pending" &&
                          status !== "Blocked" &&
                          status !== "Disabled" &&
                          status !== "Not eligible";

                        return (

                          <tr
                            key={venue.venueId}
                            className="border-b border-[#ebdcb9] bg-white"
                          >

                            <td className="p-3 font-semibold">
                              {venue.venueName}
                            </td>

                            <td className="p-3">
                              {venue.venueType.replaceAll("_", " ")}
                            </td>

                            <td className="p-3">
                              {venue.lectureCapacity}
                            </td>

                            <td className="p-3">
                              {venue.examCapacity ?? "—"}
                            </td>

                            <td className="p-3">

                              {canCheckOverlap ? allocated : "Unknown"}

                              {allocatedExams.map(exam => (

                                <p
                                  key={exam.requirementId}
                                  className="text-xs text-blue-700"
                                >
                                  {exam.moduleCode}
                                </p>

                              ))}

                            </td>

                            <td className="p-3">
                              {showRemaining ? remaining : "—"}
                            </td>

                            <td className="p-3">

                              <span className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${statusStyle(status)}`}>
                                {status}
                              </span>

                            </td>

                          </tr>

                        );
                      })}

                      {filteredVenues.length === 0 && (

                        <tr>

                          <td
                            colSpan={7}
                            className="bg-white p-4 text-center text-gray-500"
                          >
                            No matching venues found.
                          </td>

                        </tr>

                      )}

                    </tbody>

                  </table>

                </div>

                <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">

                  *Unassigned seats are calculated using the
                  currently displayed timetable only.
                  Alternative drafts of the selected timetable are excluded. Other saved bookings take precedence.
                  Availability reflects the last refresh and selected timeslot only.
                  Remaining seats do not guarantee that another
                  exam can use the same venue.
                  Final allocation requires backend validation.

                </p>

              </div>

            )}

          </>

        )}

      </div>

    </section>

  );
}