//
// "use client";
//
// import type { VenueDay } from "@/features/timetable/venueApi";
// import { localDate } from "./VenueDayCalendar";
//
// type Props = {
//   day: VenueDay | null;
//   loading: boolean;
//   error: string;
//   busySlot: number | null;
//   onBlock: (slotId: number) => void;
//   onUnblock: (slotId: number) => void;
// };
//
// export default function VenueDaySlots({
//   day,
//   loading,
//   error,
//   busySlot,
//   onBlock,
//   onUnblock,
// }: Props) {
//   const isPast = day
//     ? day.date < localDate(new Date())
//     : false;
//
//   return (
//     <section className="rounded-xl border border-gray-200 bg-white p-4">
//       <h2 className="mb-4 text-lg font-semibold">
//         Daily Availability
//       </h2>
//
//       {error && (
//         <div
//           role="alert"
//           className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700"
//         >
//           {error}
//         </div>
//       )}
//
//       {loading ? (
//         <p className="py-6 text-center text-gray-500">
//           Loading time slots...
//         </p>
//       ) : !day ? (
//         <p className="py-6 text-center text-gray-500">
//           Select a date to view availability.
//         </p>
//       ) : (
//         <>
//           <h3 className="mb-3 font-medium">
//             {new Date(
//               `${day.date}T00:00:00`
//             ).toLocaleDateString("en-GB", {
//               weekday: "long",
//               day: "numeric",
//               month: "long",
//               year: "numeric",
//             })}
//           </h3>
//
//           {day.holiday && (
//             <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
//               Holiday: {day.holiday}
//             </div>
//           )}
//
//           {isPast && (
//             <div className="mb-4 rounded-lg bg-gray-100 p-3 text-sm text-gray-600">
//               Past date — view only.
//             </div>
//           )}
//
//           {day.slots.length === 0 ? (
//             <p className="py-6 text-center text-gray-500">
//               No time slots for this date.
//             </p>
//           ) : (
//             <div className="max-h-[600px] overflow-y-auto">
//               {day.slots.map((slot) => (
//                 <div
//                   key={slot.slotId}
//                   className="flex flex-wrap items-center gap-3 border-b border-gray-100 py-3"
//                 >
//                   <span className="w-28 shrink-0 text-sm font-medium">
//                     {slot.start}–{slot.end}
//                   </span>
//
//                   <div className="min-w-0 flex-1">
//                     {slot.status === "AVAILABLE" && (
//                       <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700">
//                         Available
//                       </span>
//                     )}
//
//                     {slot.status === "BLOCKED" && (
//                       <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-medium text-red-700">
//                         Blocked by admin
//                       </span>
//                     )}
//
//                     {slot.status === "BOOKED" && (
//                       <div className="space-y-2">
//                         <span className="rounded-full bg-blue-100 px-3 py-1 text-xs font-medium text-blue-700">
//                           Booked
//                         </span>
//
//                         {slot.events.map((event) => (
//                           <div
//                             key={`${event.timetableId}-${event.eventId}`}
//                             className="rounded-lg bg-blue-50 p-2 text-sm text-blue-800"
//                           >
//                             {event.moduleCode}{" "}
//                             {event.moduleName}
//                             {" · "}
//                             {event.eventType}
//                             {" · v"}
//                             {event.version}{" "}
//                             {event.timetableStatus}
//                           </div>
//                         ))}
//                       </div>
//                     )}
//                   </div>
//
//                   {!isPast &&
//                     slot.status === "AVAILABLE" && (
//                       <button
//                         type="button"
//                         disabled={busySlot !== null}
//                         onClick={() => onBlock(slot.slotId)}
//                         className="rounded-lg border border-red-300 px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:opacity-50"
//                       >
//                         {busySlot === slot.slotId
//                           ? "Saving..."
//                           : "Block"}
//                       </button>
//                     )}
//
//                   {!isPast &&
//                     slot.status === "BLOCKED" && (
//                       <button
//                         type="button"
//                         disabled={busySlot !== null}
//                         onClick={() =>
//                           onUnblock(slot.slotId)
//                         }
//                         className="rounded-lg border border-green-300 px-3 py-1.5 text-sm text-green-700 hover:bg-green-50 disabled:opacity-50"
//                       >
//                         {busySlot === slot.slotId
//                           ? "Saving..."
//                           : "Unblock"}
//                       </button>
//                     )}
//                 </div>
//               ))}
//             </div>
//           )}
//         </>
//       )}
//     </section>
//   );
// }


"use client";

import type { VenueDay } from "@/features/timetable/venueApi";
import { localDate } from "./VenueDayCalendar";
import {
  groupDaySlots,
  type DaySlotGroup,
} from "../utils/groupDaySlots";

type Props = {
  day: VenueDay | null;
  loading: boolean;
  error: string;
  busySlot: number | null;
  onBlock: (slotId: number) => void;
  // All slots of one unavailable block
  onUnblock: (slotIds: number[]) => void;
};

// Event name and type of a booked slot, on one line.
function Details({
                   name,
                   type,
                   className,
                 }: {
  name: string | null | undefined;
  type: string | null | undefined;
  className: string;
}) {
  return (
      <dl className={`flex flex-wrap items-center gap-x-4 gap-y-1 text-sm ${className}`}>
        <div className="flex gap-1.5">
          <dt className="font-medium">Event name:</dt>
          <dd>{name || "—"}</dd>
        </div>
        <div className="flex gap-1.5">
          <dt className="font-medium">Event type:</dt>
          <dd>{type ? type.replaceAll("_", " ") : "—"}</dd>
        </div>
      </dl>
  );
}

// One continuous block for back-to-back unavailable slots: a booked event
// is shown once at the start, then each time slot.
function UnavailableBlock({
                            group,
                            isPast,
                            busySlot,
                            onUnblock,
                          }: {
  group: DaySlotGroup;
  isPast: boolean;
  busySlot: number | null;
  onUnblock: (slotIds: number[]) => void;
}) {
  const booked = group.status === "BOOKED";
  const first = group.slots[0];

  const tone = booked
      ? {
        box: "border-blue-200 bg-blue-50",
        line: "border-blue-100",
        badge: "bg-blue-100 text-blue-700",
        text: "text-blue-800",
      }
      : {
        box: "border-red-200 bg-red-50",
        line: "border-red-100",
        badge: "bg-red-100 text-red-700",
        text: "text-red-800",
      };


  return (
      <div className={`my-2 overflow-hidden rounded-lg border ${tone.box}`}>
        {/* First slot of the period (a booked event is shown once) */}
        <div className="flex flex-wrap items-center gap-3 px-3 py-2">
        <span className="w-28 shrink-0 text-sm font-medium">
          {first.start}–{first.end}
        </span>

          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
          <span className={`rounded-full px-3 py-1 text-xs font-medium ${tone.badge}`}>
            {booked ? "Unavailable · Booked" : "Unavailable · Blocked by admin"}
          </span>

            {booked &&
                first.events.map((event) => (
                    <Details
                        key={`${event.timetableId}-${event.eventId}`}
                        className={tone.text}
                        name={`${event.moduleCode} ${event.moduleName}`}
                        type={event.eventType}
                    />
                ))}
          </div>

          {/* One Unblock for the whole period */}
          {!isPast && !booked && (
              <button
                  type="button"
                  disabled={busySlot !== null}
                  onClick={() => onUnblock(group.slots.map((s) => s.slotId))}
                  className="rounded-lg border border-green-300 bg-white px-3 py-1.5 text-sm text-green-700 hover:bg-green-50 disabled:opacity-50"
              >
                {busySlot === first.slotId ? "Saving..." : "Unblock"}
              </button>
          )}
        </div>

        {/* Remaining slots of the same period */}
        {group.slots.slice(1).map((slot) => (
            <div
                key={slot.slotId}
                className={`flex items-center gap-3 border-t px-3 py-2 ${tone.line}`}
            >
          <span className="w-28 shrink-0 text-sm font-medium">
            {slot.start}–{slot.end}
          </span>
            </div>
        ))}
      </div>
  );
}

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

              {day.slots.length > 0 && (
                  <div className="mb-3 flex flex-wrap gap-4 text-xs">
              <span className="text-green-700">
                ● Available ({day.slots.filter((s) => s.status === "AVAILABLE").length})
              </span>
                    <span className="text-red-700">
                ● Unavailable ({day.slots.filter((s) => s.status !== "AVAILABLE").length})
              </span>
                  </div>
              )}

              {day.slots.length === 0 ? (
                  <p className="py-6 text-center text-gray-500">
                    No time slots for this date.
                  </p>
              ) : (
                  <div className="max-h-[600px] overflow-y-auto">
                    {groupDaySlots(day.slots).map((group) =>
                        group.status === "AVAILABLE" ? (
                            group.slots.map((slot) => (
                                <div
                                    key={slot.slotId}
                                    className="flex flex-wrap items-center gap-3 border-b border-gray-100 py-3"
                                >
                      <span className="w-28 shrink-0 text-sm font-medium">
                        {slot.start}–{slot.end}
                      </span>

                                  <div className="min-w-0 flex-1">
                        <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700">
                          Available
                        </span>
                                  </div>

                                  {!isPast && (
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
                                </div>
                            ))
                        ) : (
                            <UnavailableBlock
                                key={group.slots[0].slotId}
                                group={group}
                                isPast={isPast}
                                busySlot={busySlot}
                                onUnblock={onUnblock}
                            />
                        )
                    )}
                  </div>
              )}
            </>
        )}
      </section>
  );
}