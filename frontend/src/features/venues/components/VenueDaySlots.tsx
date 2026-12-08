
"use client";

import type { VenueDay } from "@/features/timetable/venueApi";
import { localDate } from "./VenueDayCalendar";

type Props = {
  day: VenueDay | null;
  loading: boolean;
  error: string;
  busySlot: number | null;
  onBlock: (slotId: number) => void;
  onUnblock: (slotId: number) => void;
};

export default function VenueDaySlots({
  day,
  loading,
  error,
  busySlot,
  onBlock,
  onUnblock,
}: Props) {
  const isPast = day
    ? day.date < localDate(new Date())
    : false;

  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4">
      <h2 className="mb-4 text-lg font-semibold">
        Daily Availability
      </h2>

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="py-6 text-center text-gray-500">
          Loading time slots...
        </p>
      ) : !day ? (
        <p className="py-6 text-center text-gray-500">
          Select a date to view availability.
        </p>
      ) : (
        <>
          <h3 className="mb-3 font-medium">
            {new Date(
              `${day.date}T00:00:00`
            ).toLocaleDateString("en-GB", {
              weekday: "long",
              day: "numeric",
              month: "long",
              year: "numeric",
            })}
          </h3>

          {day.holiday && (
            <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
              Holiday: {day.holiday}
            </div>
          )}

          {isPast && (
            <div className="mb-4 rounded-lg bg-gray-100 p-3 text-sm text-gray-600">
              Past date — view only.
            </div>
          )}

          {day.slots.length === 0 ? (
            <p className="py-6 text-center text-gray-500">
              No time slots for this date.
            </p>
          ) : (
            <div className="max-h-[600px] overflow-y-auto">
              {day.slots.map((slot) => (
                <div
                  key={slot.slotId}
                  className="flex flex-wrap items-center gap-3 border-b border-gray-100 py-3"
                >
                  <span className="w-28 shrink-0 text-sm font-medium">
                    {slot.start}–{slot.end}
                  </span>

                  <div className="min-w-0 flex-1">
                    {slot.status === "AVAILABLE" && (
                      <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700">
                        Available
                      </span>
                    )}

                    {slot.status === "BLOCKED" && (
                      <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-medium text-red-700">
                        Blocked by admin
                      </span>
                    )}

                    {slot.status === "BOOKED" && (
                      <div className="space-y-2">
                        <span className="rounded-full bg-blue-100 px-3 py-1 text-xs font-medium text-blue-700">
                          Booked
                        </span>

                        {slot.events.map((event) => (
                          <div
                            key={`${event.timetableId}-${event.eventId}`}
                            className="rounded-lg bg-blue-50 p-2 text-sm text-blue-800"
                          >
                            {event.moduleCode}{" "}
                            {event.moduleName}
                            {" · "}
                            {event.eventType}
                            {" · v"}
                            {event.version}{" "}
                            {event.timetableStatus}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {!isPast &&
                    slot.status === "AVAILABLE" && (
                      <button
                        type="button"
                        disabled={busySlot !== null}
                        onClick={() => onBlock(slot.slotId)}
                        className="rounded-lg border border-red-300 px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:opacity-50"
                      >
                        {busySlot === slot.slotId
                          ? "Saving..."
                          : "Block"}
                      </button>
                    )}

                  {!isPast &&
                    slot.status === "BLOCKED" && (
                      <button
                        type="button"
                        disabled={busySlot !== null}
                        onClick={() =>
                          onUnblock(slot.slotId)
                        }
                        className="rounded-lg border border-green-300 px-3 py-1.5 text-sm text-green-700 hover:bg-green-50 disabled:opacity-50"
                      >
                        {busySlot === slot.slotId
                          ? "Saving..."
                          : "Unblock"}
                      </button>
                    )}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
