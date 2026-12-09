//
// "use client";
//
// import { useEffect, useState } from "react";
// import {
//   venueDayApi,
//   type VenueHoliday,
// } from "@/features/timetable/venueApi";
//
// type Props = {
//   selectedDate: string;
//   onSelectDate: (date: string) => void;
// };
//
// export function localDate(date: Date): string {
//   const year = date.getFullYear();
//   const month = String(date.getMonth() + 1).padStart(2, "0");
//   const day = String(date.getDate()).padStart(2, "0");
//
//   return `${year}-${month}-${day}`;
// }
//
// export default function VenueDayCalendar({
//   selectedDate,
//   onSelectDate,
// }: Props) {
//   const [month, setMonth] = useState(
//     () => new Date(`${selectedDate}T00:00:00`)
//   );
//
//   const [availableDates, setAvailableDates] =
//     useState<string[]>([]);
//
//   const [holidays, setHolidays] =
//     useState<VenueHoliday[]>([]);
//
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState("");
//
//   const year = month.getFullYear();
//   const monthIndex = month.getMonth();
//
//   const firstDay = new Date(year, monthIndex, 1);
//   const lastDay = new Date(year, monthIndex + 1, 0);
//
//   const from = localDate(firstDay);
//   const to = localDate(lastDay);
//
//   const offset = (firstDay.getDay() + 6) % 7;
//
//   useEffect(() => {
//   const controller = new AbortController();
//
//   Promise.all([
//       venueDayApi.dates(from, to, controller.signal),
//       venueDayApi.holidays(from, to, controller.signal),
//     ])
//       .then(([dates, holidayList]) => {
//         if (controller.signal.aborted) return;
//
//         setAvailableDates(dates);
//         setHolidays(holidayList);
//       })
//       .catch((err: unknown) => {
//         if (controller.signal.aborted) return;
//
//         setError(
//           err instanceof Error
//             ? err.message
//             : "Failed to load calendar."
//         );
//       })
//       .finally(() => {
//         if (!controller.signal.aborted) {
//           setLoading(false);
//         }
//       });
//
//     return () => controller.abort();
//   }, [from, to]);
//
//   function changeMonth(amount: number) {
//   setLoading(true);
//   setError("");
//   setAvailableDates([]);
//   setHolidays([]);
//
//   setMonth(
//     new Date(year, monthIndex + amount, 1)
//   );
// }
//
//   return (
//     <section className="rounded-xl border border-gray-200 bg-white p-4">
//       <div className="mb-4 flex items-center justify-between">
//         <button
//           type="button"
//           onClick={() => changeMonth(-1)}
//           className="rounded-lg border px-3 py-2"
//           aria-label="Previous month"
//         >
//           ←
//         </button>
//
//         <h2 className="font-semibold">
//           {month.toLocaleDateString("en-GB", {
//             month: "long",
//             year: "numeric",
//           })}
//         </h2>
//
//         <button
//           type="button"
//           onClick={() => changeMonth(1)}
//           className="rounded-lg border px-3 py-2"
//           aria-label="Next month"
//         >
//           →
//         </button>
//       </div>
//
//       {loading && (
//         <p className="mb-3 text-sm text-gray-500">
//           Loading calendar...
//         </p>
//       )}
//
//       {error && (
//         <p className="mb-3 text-sm text-red-600">
//           {error}
//         </p>
//       )}
//
//       <div className="grid grid-cols-7 gap-2 text-center">
//         {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(
//           (day) => (
//             <div
//               key={day}
//               className="py-2 text-xs font-semibold text-gray-500"
//             >
//               {day}
//             </div>
//           )
//         )}
//
//         {Array.from({ length: offset }, (_, i) => (
//           <div key={`empty-${i}`} />
//         ))}
//
//         {Array.from(
//           { length: lastDay.getDate() },
//           (_, i) => {
//             const day = i + 1;
//             const date = localDate(
//               new Date(year, monthIndex, day)
//             );
//
//             const holiday = holidays.find(
//               (item) => item.date === date
//             );
//
//             const disabled =
//               loading || !availableDates.includes(date);
//
//             const selected = selectedDate === date;
//
//             return (
//               <button
//                 key={date}
//                 type="button"
//                 disabled={disabled}
//                 title={holiday?.name}
//                 aria-pressed={selected}
//                 onClick={() => onSelectDate(date)}
//                 className={[
//                   "rounded-lg border py-3 text-sm",
//                   selected
//                     ? "border-amber-900 bg-amber-900 text-white"
//                     : holiday
//                       ? "border-red-200 bg-red-50 text-red-600"
//                       : "border-gray-200 hover:bg-gray-100",
//                   disabled
//                     ? "cursor-not-allowed opacity-40"
//                     : "",
//                 ].join(" ")}
//               >
//                 {day}
//               </button>
//             );
//           }
//         )}
//       </div>
//
//       <div className="mt-4 flex flex-wrap gap-4 text-xs">
//         <span className="text-red-600">● Holiday</span>
//         <span className="text-amber-900">● Selected date</span>
//         <span className="text-gray-400">● No slots</span>
//       </div>
//     </section>
//   );}


"use client";

import { useEffect, useState } from "react";
import {
  venueDayApi,
  type VenueHoliday,
} from "@/features/timetable/venueApi";

type Props = {
  selectedDate: string;
  onSelectDate: (date: string) => void;
  // Smaller cells for the corner calendar on the availability page
  compact?: boolean;
};

export function localDate(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
}

export default function VenueDayCalendar({
                                           selectedDate,
                                           onSelectDate,
                                           compact = false,
                                         }: Props) {
  const [month, setMonth] = useState(
      () => new Date(`${selectedDate}T00:00:00`)
  );

  const [availableDates, setAvailableDates] =
      useState<string[]>([]);

  const [holidays, setHolidays] =
      useState<VenueHoliday[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const year = month.getFullYear();
  const monthIndex = month.getMonth();

  const firstDay = new Date(year, monthIndex, 1);
  const lastDay = new Date(year, monthIndex + 1, 0);

  const from = localDate(firstDay);
  const to = localDate(lastDay);

  const offset = (firstDay.getDay() + 6) % 7;

  useEffect(() => {
    const controller = new AbortController();

    Promise.all([
      venueDayApi.dates(from, to, controller.signal),
      venueDayApi.holidays(from, to, controller.signal),
    ])
        .then(([dates, holidayList]) => {
          if (controller.signal.aborted) return;

          setAvailableDates(dates);
          setHolidays(holidayList);
        })
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;

          setError(
              err instanceof Error
                  ? err.message
                  : "Failed to load calendar."
          );
        })
        .finally(() => {
          if (!controller.signal.aborted) {
            setLoading(false);
          }
        });

    return () => controller.abort();
  }, [from, to]);

  function changeMonth(amount: number) {
    setLoading(true);
    setError("");
    setAvailableDates([]);
    setHolidays([]);

    setMonth(
        new Date(year, monthIndex + amount, 1)
    );
  }

  return (
      <section className={`rounded-xl border border-gray-200 bg-white ${compact ? "p-3" : "p-4"}`}>
        <div className={`${compact ? "mb-2" : "mb-4"} flex items-center justify-between`}>
          <button
              type="button"
              onClick={() => changeMonth(-1)}
              className={`rounded-lg border ${compact ? "px-2 py-1 text-sm" : "px-3 py-2"}`}
              aria-label="Previous month"
          >
            ←
          </button>

          <h2 className={`font-semibold ${compact ? "text-sm" : ""}`}>
            {month.toLocaleDateString("en-GB", {
              month: "long",
              year: "numeric",
            })}
          </h2>

          <button
              type="button"
              onClick={() => changeMonth(1)}
              className={`rounded-lg border ${compact ? "px-2 py-1 text-sm" : "px-3 py-2"}`}
              aria-label="Next month"
          >
            →
          </button>
        </div>

        {loading && (
            <p className="mb-3 text-sm text-gray-500">
              Loading calendar...
            </p>
        )}

        {error && (
            <p className="mb-3 text-sm text-red-600">
              {error}
            </p>
        )}

        <div className={`grid grid-cols-7 text-center ${compact ? "gap-1" : "gap-2"}`}>
          {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(
              (day) => (
                  <div
                      key={day}
                      className={`${compact ? "py-1" : "py-2"} text-xs font-semibold text-gray-500`}
                  >
                    {day}
                  </div>
              )
          )}

          {Array.from({ length: offset }, (_, i) => (
              <div key={`empty-${i}`} />
          ))}

          {Array.from(
              { length: lastDay.getDate() },
              (_, i) => {
                const day = i + 1;
                const date = localDate(
                    new Date(year, monthIndex, day)
                );

                const holiday = holidays.find(
                    (item) => item.date === date
                );

                const disabled =
                    loading || !availableDates.includes(date);

                const selected = selectedDate === date;

                return (
                    <button
                        key={date}
                        type="button"
                        disabled={disabled}
                        title={holiday?.name}
                        aria-pressed={selected}
                        onClick={() => onSelectDate(date)}
                        className={[
                          compact
                              ? "rounded-md border py-1 text-xs"
                              : "rounded-lg border py-3 text-sm",
                          selected
                              ? "border-amber-900 bg-amber-900 text-white"
                              : holiday
                                  ? "border-red-200 bg-red-50 text-red-600"
                                  : "border-gray-200 hover:bg-gray-100",
                          disabled
                              ? "cursor-not-allowed opacity-40"
                              : "",
                        ].join(" ")}
                    >
                      {day}
                    </button>
                );
              }
          )}
        </div>

        <div className={`${compact ? "mt-2 gap-3" : "mt-4 gap-4"} flex flex-wrap text-xs`}>
          <span className="text-red-600">● Holiday</span>
          <span className="text-amber-900">● Selected date</span>
          <span className="text-gray-400">● No slots</span>
        </div>
      </section>
  );}


