//
// "use client";
//
// import { useEffect, useState } from "react";
// import { validateVenueForm } from "../../../features/timetable/utils/venueValidation";
//
// import VenueDayCalendar, { localDate } from "@/features/venues/components/VenueDayCalendar";
// import VenueDaySlots from "@/features/venues/components/VenueDaySlots";
// import { venueDayApi, type VenueDay } from "@/features/timetable/venueApi";
//
// const types = [
//   "COMPUTER_CENTER",
//   "LECTURE_HALL",
//   "AUDITORIUM",
//   "LECTURE_THEATRE",
//   "DRAWING_OFFICE",
// ];
//
// type Venue = {
//   venueId: number;
//   venueName: string;
//   venueType: string;
//   lectureCapacity: number;
//   examCapacity: number | null;
//   priority: number;
//   isAvailableForExams: boolean;
// };
//
// const empty = {
//   venueName: "",
//   venueType: "LECTURE_HALL",
//   lectureCapacity: "",
//   examCapacity: "",
//   priority: "1",
//   isAvailableForExams: true,
// };
//
// // API communication
// async function api<T>(
//   path = "",
//   method = "GET",
//   body?: unknown
// ): Promise<T> {
//   const r = await fetch(`/api/venues${path}`, {
//     method,
//     headers:
//       body === undefined
//         ? {}
//         : { "Content-Type": "application/json" },
//     body:
//       body === undefined
//         ? undefined
//         : JSON.stringify(body),
//   });
//
//   if (r.status === 204) {
//     return undefined as T;
//   }
//
//   const data = await r.json();
//
//   if (!r.ok) {
//     throw new Error(
//       [data.message, ...(data.details ?? [])].join(" — ")
//     );
//   }
//
//   return data;
// }
//
// export default function VenuePage() {
//   const [venues, setVenues] = useState<Venue[]>([]);
//   const [activeVenueId, setActiveVenueId] = useState<number | null>(null);
//
//   const [selected, setSelected] =
//     useState<Venue | null>(null);
//
//   const [mode, setMode] = useState("");
//   const [form, setForm] = useState(empty);
//
//   const [errors, setErrors] =
//     useState<Record<string, string>>({});
//
//   const [message, setMessage] = useState("");
//   const [listError, setListError] = useState("");
//   const [busy, setBusy] = useState(false);
//   const [search, setSearch] = useState("");
//
//
//   // Load venues from the backend
//   async function refresh() {
//     try {
//       setVenues(await api<Venue[]>());
//       setListError("");
//     } catch (e) {
//       setListError(String(e));
//     }
//   }
//
//   useEffect(() => {
//   let cancelled = false;
//
//   api<Venue[]>()
//     .then((data) => {
//       if (!cancelled) {
//         setVenues(data);
//         setListError("");
//       }
//     })
//     .catch((e) => {
//       if (!cancelled) {
//         setListError(String(e));
//       }
//     });
//
//   return () => {
//     cancelled = true;
//   };
// }, []);
//
//   // Open add, edit, view or delete panel
//   function open(m: string, v: Venue | null = null) {
//     setMode(m);
//     setSelected(v);
//     setErrors({});
//     setMessage("");
//
//
//     setForm(
//       v
//         ? {
//             venueName: v.venueName,
//             venueType: v.venueType,
//             lectureCapacity: String(v.lectureCapacity),
//             examCapacity:
//               v.examCapacity === null
//                 ? ""
//                 : String(v.examCapacity),
//             priority: String(v.priority),
//             isAvailableForExams: v.isAvailableForExams,
//           }
//         : empty
//     );
//   }
//
//   // Validate and save venue
//   async function save(e: React.FormEvent) {
//     e.preventDefault();
//
//     // Use the separate validation utility
//     const err = validateVenueForm(form);
//
//     setErrors(err);
//
//     // Stop submission if validation fails
//     if (Object.keys(err).length > 0) {
//       return;
//     }
//
//     setBusy(true);
//     setMessage("");
//
//     try {
//       await api(
//         selected ? `/${selected.venueId}` : "",
//         selected ? "PUT" : "POST",
//         {
//           ...form,
//           lectureCapacity: Number(form.lectureCapacity),
//           examCapacity: form.examCapacity.trim()
//             ? Number(form.examCapacity)
//             : null,
//           priority: Number(form.priority),
//         }
//       );
//
//       setMode("");
//       await refresh();
//     } catch (e) {
//       setMessage(String(e));
//     } finally {
//       setBusy(false);
//     }
//   }
//
//   // Delete venue
//   async function remove() {
//     if (!selected) return;
//
//     setBusy(true);
//
//     try {
//       await api(`/${selected.venueId}`, "DELETE");
//       if (activeVenueId === selected.venueId) setActiveVenueId(null);
//
//       setMode("");
//       await refresh();
//     } catch (e) {
//       setMessage(String(e));
//     } finally {
//       setBusy(false);
//     }
//   }
//
//   // UI styles
//   const input =
//     "mt-2 w-full rounded-xl border border-[#d9c59f] bg-white px-3 py-2.5 text-sm";
//
//   const button =
//     "rounded-xl bg-[#4b2a0a] px-5 py-3 text-sm font-semibold text-white hover:bg-[#633a12] disabled:opacity-50";
//
//   const secondary =
//     "rounded-xl border border-[#d9c59f] px-3 py-2 text-sm font-semibold text-[#4b2a0a] hover:bg-[#fbf7ee] disabled:opacity-50";
//
//   const danger =
//     "rounded-xl border border-rose-200 px-3 py-2 text-sm font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50";
//
//   return (
//     <section className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
//       {/* Page header */}
//       <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#ebdcb9] pb-5">
//         <div>
//           <p className="text-xs font-bold uppercase tracking-widest text-[#916528]">
//             Academic planning
//           </p>
//
//           <h1 className="mt-2 text-3xl font-bold text-[#4b2a0a]">
//             Venue Management
//           </h1>
//
//           <p className="mt-2 text-sm text-[#7a4a1d]">
//             Manage venues, seating capacities and exam
//             availability.
//           </p>
//         </div>
//
//         <button
//           className={button}
//           disabled={busy}
//           onClick={() => open("add")}
//         >
//           + Add Venue
//         </button>
//       </header>
//
//       <div className="grid items-start gap-6 lg:grid-cols-[minmax(260px,1fr)_minmax(0,2fr)]">
//         <div className="space-y-3">
//           <input aria-label="Search venues" className={input} placeholder="Search venues" value={search} onChange={(e) => setSearch(e.target.value)} />
//           {listError && <p role="alert" className="text-red-700">{listError} <button onClick={refresh}>Retry</button></p>}
//           {venues.filter(v => v.venueName.toLowerCase().includes(search.toLowerCase())).map(v => (
//             <div key={v.venueId} className={`rounded-xl border bg-white p-3 ${activeVenueId === v.venueId ? "border-[#4b2a0a]" : "border-[#ebdcb9]"}`}>
//               <button type="button" aria-pressed={activeVenueId === v.venueId} className="w-full text-left font-semibold text-[#4b2a0a]" onClick={() => setActiveVenueId(v.venueId)}>{v.venueName}</button>
//               <p className="my-2 text-sm text-gray-600">{v.venueType.replaceAll("_", " ")} · Lecture: {v.lectureCapacity} · Exam: {v.examCapacity ?? "—"} · {v.isAvailableForExams ? "Enabled" : "Disabled"}</p>
//               <div className="flex flex-wrap gap-2">
//                 {["view", "edit", "delete"].map(m => <button key={m} disabled={busy} className={m === "delete" ? danger : secondary} onClick={() => open(m, v)}>{m.charAt(0).toUpperCase() + m.slice(1)}</button>)}
//               </div>
//             </div>
//           ))}
//           {!venues.length && !listError && <p>No venues loaded.</p>}
//         </div>
//         {venues.some(v => v.venueId === activeVenueId) && activeVenueId !== null ? (
//           <DayPanel key={activeVenueId} venueId={activeVenueId} venueName={venues.find(v => v.venueId === activeVenueId)!.venueName} />
//         ) : <p className="rounded-xl border p-6 text-gray-500">Select a venue to view daily availability.</p>}
//       </div>
//
//       {/* Venue operation panel */}
//       {mode && (
//         <div className="space-y-5 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6">
//           <div className="flex items-center justify-between gap-3 border-b border-[#ebdcb9] pb-4">
//             <h2 className="text-lg font-bold capitalize text-[#4b2a0a]">
//               {`${mode} venue`}
//             </h2>
//
//             <button
//               className={secondary}
//               disabled={busy}
//               onClick={() => setMode("")}
//             >
//               Close
//             </button>
//           </div>
//
//           {/* Add and edit venue form */}
//           {(mode === "add" || mode === "edit") && (
//             <form
//               onSubmit={save}
//               noValidate
//               className="grid gap-5 sm:grid-cols-2"
//             >
//               {(
//                 [
//                   ["venueName", "Venue name"],
//                   ["lectureCapacity", "Lecture capacity"],
//                   [
//                     "examCapacity",
//                     "Exam capacity (optional)",
//                   ],
//                   ["priority", "Priority"],
//                 ] as const
//               ).map(([k, label]) => (
//                 <label
//                   key={k}
//                   className="block text-sm font-semibold"
//                 >
//                   {label}
//
//                   <input
//                     className={`${input} ${
//                       errors[k] ? "border-red-600" : ""
//                     }`}
//                     aria-invalid={!!errors[k]}
//                     value={form[k]}
//                     onChange={(e) => {
//                       setForm({
//                         ...form,
//                         [k]: e.target.value,
//                       });
//
//                       setErrors({
//                         ...errors,
//                         [k]: "",
//                       });
//                     }}
//                   />
//
//                   {errors[k] && (
//                     <span
//                       role="alert"
//                       className="block text-sm text-red-700"
//                     >
//                       {errors[k]}
//                     </span>
//                   )}
//                 </label>
//               ))}
//
//               {/* Venue type */}
//               <label className="block text-sm font-semibold">
//                 Venue type
//
//                 <select
//                   className={input}
//                   value={form.venueType}
//                   onChange={(e) =>
//                     setForm({
//                       ...form,
//                       venueType: e.target.value,
//                     })
//                   }
//                 >
//                   {types.map((t) => (
//                     <option key={t}>{t}</option>
//                   ))}
//                 </select>
//               </label>
//
//               {/* Exam availability checkbox */}
//               <label className="block text-sm font-semibold">
//                 <input
//                   className="mr-2 accent-[#4b2a0a]"
//                   type="checkbox"
//                   checked={form.isAvailableForExams}
//                   onChange={(e) =>
//                     setForm({
//                       ...form,
//                       isAvailableForExams:
//                         e.target.checked,
//                     })
//                   }
//                 />
//                 Available for exams
//               </label>
//
//               {/* Form buttons */}
//               <div className="flex gap-3 sm:col-span-2">
//                 <button
//                   className={button}
//                   disabled={busy}
//                 >
//                   Save venue
//                 </button>
//
//                 <button
//                   type="button"
//                   className={secondary}
//                   disabled={busy}
//                   onClick={() => setMode("")}
//                 >
//                   Cancel
//                 </button>
//               </div>
//             </form>
//           )}
//
//           {/* View venue details */}
//           {mode === "view" && selected && (
//             <dl>
//               {Object.entries(selected).map(([k, v]) => (
//                 <div
//                   key={k}
//                   className="flex justify-between border-b p-2"
//                 >
//                   <dt>{k}</dt>
//                   <dd>{String(v ?? "—")}</dd>
//                 </div>
//               ))}
//             </dl>
//           )}
//
//           {/* Delete confirmation */}
//           {mode === "delete" && (
//             <>
//               <p>
//                 Delete {selected?.venueName}? This cannot
//                 be undone.
//               </p>
//
//               <button
//                 className={danger}
//                 disabled={busy}
//                 onClick={remove}
//               >
//                 Confirm delete
//               </button>
//             </>
//           )}
//
//           {/* Operation error message */}
//           {message && (
//             <p role="alert" className="text-red-700">
//               {message}
//             </p>
//           )}
//         </div>
//       )}
//     </section>
//   );
// }
//
// function DayPanel({ venueId, venueName }: { venueId: number; venueName: string }) {
//   const [date, setDate] = useState(() => localDate(new Date()));
//   const [result, setResult] = useState<VenueDay | null>(null);
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState("");
//   const [busySlot, setBusySlot] = useState<number | null>(null);
//   const [revision, setRevision] = useState(0);
//
//   useEffect(() => {
//   const controller = new AbortController();
//   venueDayApi.day(venueId, date, controller.signal)
//       .then(data => { if (!controller.signal.aborted) setResult(data); })
//       .catch(e => { if (!controller.signal.aborted) { setResult(null); setError(String(e)); } })
//       .finally(() => { if (!controller.signal.aborted) setLoading(false); });
//     return () => controller.abort();
//   }, [venueId, date, revision]);
//
//   async function changeBlock(slotId: number, method: "PUT" | "DELETE") {
//     if (busySlot !== null || loading || result?.date !== date || date < localDate(new Date())) return;
//     setBusySlot(slotId);
//     setError("");
//     try {
//       await api(`/${venueId}/blocks/${slotId}`, method);
//     } catch (e) {
//       setError(e instanceof Error ? e.message : String(e));
//     } finally {
//       setLoading(true);
//       setRevision(n => n + 1);
//       setBusySlot(null);
//     }
//   }
//
//   return <div className="min-w-0 space-y-4">
//     <h2 className="text-xl font-bold text-[#4b2a0a]">{venueName}</h2>
//     <VenueDayCalendar selectedDate={date} onSelectDate={next => {
//       if (busySlot !== null || next === date) return;
//       setError(""); setResult(null); setLoading(true); setDate(next);
//     }} />
//     <VenueDaySlots day={result?.date === date ? result : null} loading={loading} error={error} busySlot={busySlot} onBlock={id => void changeBlock(id, "PUT")} onUnblock={id => void changeBlock(id, "DELETE")} />
//   </div>;
// }


"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import VenueFormModal from "@/features/venues/components/VenueFormModal";
import VenueModal from "@/features/venues/components/VenueModal";
import {
  venueRequest,
  venueStyles,
  type Venue,
} from "@/features/venues/venueRequest";

export default function VenuePage() {
  const [venues, setVenues] = useState<Venue[]>([]);

  // "add" opens the Add Venue popup, a venue opens the delete confirmation
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<Venue | null>(null);

  const [message, setMessage] = useState("");
  const [listError, setListError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");

  // Load venues from the backend
  async function refresh() {
    try {
      setVenues(await venueRequest<Venue[]>());
      setListError("");
    } catch (e) {
      setListError(String(e));
    } finally {
      setLoaded(true);
    }
  }

  useEffect(() => {
    let cancelled = false;

    venueRequest<Venue[]>()
        .then((data) => {
          if (!cancelled) {
            setVenues(data);
            setListError("");
          }
        })
        .catch((e) => {
          if (!cancelled) {
            setListError(String(e));
          }
        })
        .finally(() => {
          if (!cancelled) setLoaded(true);
        });

    return () => {
      cancelled = true;
    };
  }, []);

  // Delete venue
  async function remove() {
    if (!deleting) return;

    setBusy(true);
    setMessage("");

    try {
      await venueRequest(`/${deleting.venueId}`, "DELETE");

      setDeleting(null);
      await refresh();
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  const { input, button, secondary, danger } = venueStyles;

  const shown = venues.filter((v) =>
      v.venueName.toLowerCase().includes(search.toLowerCase())
  );

  return (
      <section className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
        {/* Page header */}
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#ebdcb9] pb-5">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-[#916528]">
              Academic planning
            </p>

            <h1 className="mt-2 text-3xl font-bold text-[#4b2a0a]">
              Venue Management
            </h1>

            <p className="mt-2 text-sm text-[#7a4a1d]">
              Manage venues, seating capacities and exam
              availability.
            </p>
          </div>

          <button
              className={button}
              disabled={busy}
              onClick={() => setAdding(true)}
          >
            + Add Venue
          </button>
        </header>

        {/* Venue list */}
        <div className="space-y-3">
          <input
              aria-label="Search venues"
              className={`${input} max-w-sm`}
              placeholder="Search venues"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
          />

          {listError && (
              <p role="alert" className="text-red-700">
                {listError} <button onClick={refresh}>Retry</button>
              </p>
          )}

          {/* One full-width row per venue, actions on the right */}
          <div className="space-y-3">
            {shown.map((v) => (
                <div
                    key={v.venueId}
                    className="flex flex-col gap-3 rounded-xl border border-[#ebdcb9] bg-white p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-[#4b2a0a]">{v.venueName}</p>

                    <p className="mt-1 text-sm text-gray-600">
                      {v.venueType.replaceAll("_", " ")} · Lecture:{" "}
                      {v.lectureCapacity} · Exam: {v.examCapacity ?? "—"} ·{" "}
                      {v.isAvailableForExams ? "Enabled" : "Disabled"}
                    </p>
                  </div>

                  <div className="flex shrink-0 flex-wrap gap-2">
                    <Link
                        href={`/admin/venues/${v.venueId}`}
                        className={secondary}
                    >
                      View
                    </Link>

                    <Link
                        href={`/admin/venues/${v.venueId}/availability`}
                        className={secondary}
                    >
                      Availability
                    </Link>

                    <button
                        disabled={busy}
                        className={danger}
                        onClick={() => {
                          setMessage("");
                          setDeleting(v);
                        }}
                    >
                      Delete
                    </button>
                  </div>
                </div>
            ))}
          </div>

          {loaded && !venues.length && !listError && <p>No venues loaded.</p>}

          {!!venues.length && !shown.length && (
              <p className="text-sm text-gray-500">
                No venues match your search.
              </p>
          )}
        </div>

        {/* Add venue popup */}
        {adding && (
            <VenueFormModal
                onClose={() => setAdding(false)}
                onSaved={() => {
                  setAdding(false);
                  void refresh();
                }}
            />
        )}

        {/* Delete confirmation popup */}
        {deleting && (
            <VenueModal
                title="Delete venue"
                busy={busy}
                onClose={() => setDeleting(null)}
            >
              <p>
                Delete {deleting.venueName}? This cannot be undone.
              </p>

              <div className="flex gap-3">
                <button className={danger} disabled={busy} onClick={remove}>
                  Confirm delete
                </button>

                <button
                    className={secondary}
                    disabled={busy}
                    onClick={() => setDeleting(null)}
                >
                  Cancel
                </button>
              </div>

              {/* Operation error message */}
              {message && (
                  <p role="alert" className="text-red-700">
                    {message}
                  </p>
              )}
            </VenueModal>
        )}
      </section>
  );
}