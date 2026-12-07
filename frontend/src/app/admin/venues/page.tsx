
"use client";

import { useEffect, useState } from "react";
import { validateVenueForm } from "../../../features/timetable/utils/venueValidation";

const types = [
  "COMPUTER_CENTER",
  "LECTURE_HALL",
  "AUDITORIUM",
  "LECTURE_THEATRE",
  "DRAWING_OFFICE",
];

type Venue = {
  venueId: number;
  venueName: string;
  venueType: string;
  lectureCapacity: number;
  examCapacity: number | null;
  priority: number;
  isAvailableForExams: boolean;
};

type Slot = {
  timeslotId: number;
  periodId: number;
  date: string;
  startTime: string | null;
  endTime: string | null;
  timeslot: string;
};

const empty = {
  venueName: "",
  venueType: "LECTURE_HALL",
  lectureCapacity: "",
  examCapacity: "",
  priority: "1",
  isAvailableForExams: true,
};

// API communication
async function api<T>(
  path = "",
  method = "GET",
  body?: unknown
): Promise<T> {
  const r = await fetch(`/api/venues${path}`, {
    method,
    headers:
      body === undefined
        ? {}
        : { "Content-Type": "application/json" },
    body:
      body === undefined
        ? undefined
        : JSON.stringify(body),
  });

  if (r.status === 204) {
    return undefined as T;
  }

  const data = await r.json();

  if (!r.ok) {
    throw new Error(
      [data.message, ...(data.details ?? [])].join(" — ")
    );
  }

  return data;
}

export default function VenuePage() {
  const [venues, setVenues] = useState<Venue[]>([]);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [blocks, setBlocks] = useState<Slot[]>([]);

  const [selected, setSelected] =
    useState<Venue | null>(null);

  const [mode, setMode] = useState("");
  const [form, setForm] = useState(empty);

  const [errors, setErrors] =
    useState<Record<string, string>>({});

  const [message, setMessage] = useState("");
  const [listError, setListError] = useState("");
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [slot, setSlot] = useState("");
  const [date, setDate] = useState("");

  // Load venues from the backend
  async function refresh() {
    try {
      setVenues(await api<Venue[]>());
      setListError("");
    } catch (e) {
      setListError(String(e));
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  // Open add, edit, view or delete panel
  function open(m: string, v: Venue | null = null) {
    setMode(m);
    setSelected(v);
    setErrors({});
    setMessage("");
    setSlot("");
    setDate("");

    setForm(
      v
        ? {
            venueName: v.venueName,
            venueType: v.venueType,
            lectureCapacity: String(v.lectureCapacity),
            examCapacity:
              v.examCapacity === null
                ? ""
                : String(v.examCapacity),
            priority: String(v.priority),
            isAvailableForExams: v.isAvailableForExams,
          }
        : empty
    );
  }

  // Load venue availability
  async function availability(v: Venue) {
    open("blocks", v);
    setBlocks([]);
    setSlots([]);
    setBusy(true);

    try {
      const [s, b] = await Promise.all([
        api<Slot[]>("/timeslots"),
        api<Slot[]>(`/${v.venueId}/blocks`),
      ]);

      setSlots(s);
      setBlocks(b);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  // Validate and save venue
  async function save(e: React.FormEvent) {
    e.preventDefault();

    // Use the separate validation utility
    const err = validateVenueForm(form);

    setErrors(err);

    // Stop submission if validation fails
    if (Object.keys(err).length > 0) {
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      await api(
        selected ? `/${selected.venueId}` : "",
        selected ? "PUT" : "POST",
        {
          ...form,
          lectureCapacity: Number(form.lectureCapacity),
          examCapacity: form.examCapacity.trim()
            ? Number(form.examCapacity)
            : null,
          priority: Number(form.priority),
        }
      );

      setMode("");
      await refresh();
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  // Delete venue
  async function remove() {
    if (!selected) return;

    setBusy(true);

    try {
      await api(`/${selected.venueId}`, "DELETE");

      setMode("");
      await refresh();
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  // Block or unblock a timeslot
  async function changeBlock(
    id: number,
    method: string
  ) {
    if (!selected) return;

    setBusy(true);
    setMessage("");

    try {
      await api(
        `/${selected.venueId}/blocks/${id}`,
        method
      );

      setBlocks(
        await api<Slot[]>(`/${selected.venueId}/blocks`)
      );

      setSlot("");
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  // UI styles
  const input =
    "mt-2 w-full rounded-xl border border-[#d9c59f] bg-white px-3 py-2.5 text-sm";

  const button =
    "rounded-xl bg-[#4b2a0a] px-5 py-3 text-sm font-semibold text-white hover:bg-[#633a12] disabled:opacity-50";

  const secondary =
    "rounded-xl border border-[#d9c59f] px-3 py-2 text-sm font-semibold text-[#4b2a0a] hover:bg-[#fbf7ee] disabled:opacity-50";

  const danger =
    "rounded-xl border border-rose-200 px-3 py-2 text-sm font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50";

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
          onClick={() => open("add")}
        >
          + Add Venue
        </button>
      </header>

      {/* Search venues */}
      <input
        aria-label="Search venues"
        className={input}
        placeholder="Search venues"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />

      {/* Venue loading error */}
      {listError && (
        <p role="alert" className="text-red-700">
          {listError}{" "}
          <button onClick={refresh}>Retry</button>
        </p>
      )}

      {/* Venue table */}
      <div className="overflow-x-auto rounded-2xl border border-[#ebdcb9] bg-white">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="bg-[#fbf7ee] text-[#4b2a0a]">
            <tr>
              {[
                "Name",
                "Type",
                "Lecture capacity",
                "Exam capacity",
                "Exam status",
                "Actions",
              ].map((h) => (
                <th className="p-3" key={h}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {venues
              .filter((v) =>
                v.venueName
                  .toLowerCase()
                  .includes(search.toLowerCase())
              )
              .map((v) => (
                <tr
                  key={v.venueId}
                  className="border-t border-[#ebdcb9] hover:bg-[#fdfaf3]"
                >
                  <td className="p-3 font-semibold text-[#4b2a0a]">
                    {v.venueName}
                  </td>

                  <td className="px-3 py-4">
                    {v.venueType.replaceAll("_", " ")}
                  </td>

                  <td className="px-3 py-4">
                    {v.lectureCapacity}
                  </td>

                  <td className="px-3 py-4">
                    {v.examCapacity ?? "—"}
                  </td>

                  <td className="px-3 py-4">
                    <span
                      className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${
                        v.isAvailableForExams
                          ? "bg-emerald-50 text-emerald-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {v.isAvailableForExams
                        ? "Enabled"
                        : "Disabled"}
                    </span>
                  </td>

                  <td className="p-3">
                    <div className="flex flex-wrap gap-2">
                      {[
                        "view",
                        "edit",
                        "delete",
                        "blocks",
                      ].map((m) => (
                        <button
                          disabled={busy}
                          key={m}
                          className={
                            m === "delete"
                              ? danger
                              : secondary
                          }
                          onClick={() =>
                            m === "blocks"
                              ? void availability(v)
                              : open(m, v)
                          }
                        >
                          {m === "blocks"
                            ? "Availability"
                            : m.charAt(0).toUpperCase() +
                              m.slice(1)}
                        </button>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>

        {!venues.length && !listError && (
          <p className="p-6 text-center text-sm text-slate-600">
            No venues loaded.
          </p>
        )}
      </div>

      {/* Venue operation panel */}
      {mode && (
        <div className="space-y-5 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3 border-b border-[#ebdcb9] pb-4">
            <h2 className="text-lg font-bold capitalize text-[#4b2a0a]">
              {mode === "blocks"
                ? "Venue availability"
                : `${mode} venue`}
            </h2>

            <button
              className={secondary}
              disabled={busy}
              onClick={() => setMode("")}
            >
              Close
            </button>
          </div>

          {/* Add and edit venue form */}
          {(mode === "add" || mode === "edit") && (
            <form
              onSubmit={save}
              noValidate
              className="grid gap-5 sm:grid-cols-2"
            >
              {(
                [
                  ["venueName", "Venue name"],
                  ["lectureCapacity", "Lecture capacity"],
                  [
                    "examCapacity",
                    "Exam capacity (optional)",
                  ],
                  ["priority", "Priority"],
                ] as const
              ).map(([k, label]) => (
                <label
                  key={k}
                  className="block text-sm font-semibold"
                >
                  {label}

                  <input
                    className={`${input} ${
                      errors[k] ? "border-red-600" : ""
                    }`}
                    aria-invalid={!!errors[k]}
                    value={form[k]}
                    onChange={(e) => {
                      setForm({
                        ...form,
                        [k]: e.target.value,
                      });

                      setErrors({
                        ...errors,
                        [k]: "",
                      });
                    }}
                  />

                  {errors[k] && (
                    <span
                      role="alert"
                      className="block text-sm text-red-700"
                    >
                      {errors[k]}
                    </span>
                  )}
                </label>
              ))}

              {/* Venue type */}
              <label className="block text-sm font-semibold">
                Venue type

                <select
                  className={input}
                  value={form.venueType}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      venueType: e.target.value,
                    })
                  }
                >
                  {types.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>

              {/* Exam availability checkbox */}
              <label className="block text-sm font-semibold">
                <input
                  className="mr-2 accent-[#4b2a0a]"
                  type="checkbox"
                  checked={form.isAvailableForExams}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      isAvailableForExams:
                        e.target.checked,
                    })
                  }
                />
                Available for exams
              </label>

              {/* Form buttons */}
              <div className="flex gap-3 sm:col-span-2">
                <button
                  className={button}
                  disabled={busy}
                >
                  Save venue
                </button>

                <button
                  type="button"
                  className={secondary}
                  disabled={busy}
                  onClick={() => setMode("")}
                >
                  Cancel
                </button>
              </div>
            </form>
          )}

          {/* View venue details */}
          {mode === "view" && selected && (
            <dl>
              {Object.entries(selected).map(([k, v]) => (
                <div
                  key={k}
                  className="flex justify-between border-b p-2"
                >
                  <dt>{k}</dt>
                  <dd>{String(v ?? "—")}</dd>
                </div>
              ))}
            </dl>
          )}

          {/* Delete confirmation */}
          {mode === "delete" && (
            <>
              <p>
                Delete {selected?.venueName}? This cannot
                be undone.
              </p>

              <button
                className={danger}
                disabled={busy}
                onClick={remove}
              >
                Confirm delete
              </button>
            </>
          )}

          {/* Venue availability management */}
          {mode === "blocks" && (
            <>
              <p>{selected?.venueName}</p>

              <label>
                Date filter

                <input
                  className={input}
                  type="date"
                  value={date}
                  onChange={(e) => {
                    setDate(e.target.value);
                    setSlot("");
                  }}
                />
              </label>

              <label>
                Timeslot

                <select
                  className={input}
                  value={slot}
                  onChange={(e) => setSlot(e.target.value)}
                >
                  <option value="">
                    Select timeslot
                  </option>

                  {slots
                    .filter(
                      (s) =>
                        (!date || s.date === date) &&
                        !blocks.some(
                          (b) =>
                            b.timeslotId === s.timeslotId
                        )
                    )
                    .map((s) => (
                      <option key={s.timeslotId} value={s.timeslotId}>
  {s.date} | {s.startTime?.slice(0, 5) ?? s.timeslot} – {s.endTime?.slice(0, 5) ?? "—"}
</option>
                    ))}
                </select>
              </label>

              <button
                className={button}
                disabled={busy || !slot}
                onClick={() =>
                  changeBlock(Number(slot), "PUT")
                }
              >
                Block timeslot
              </button>

              <h3 className="font-bold text-[#4b2a0a]">
                Blocked timeslots
              </h3>

              {blocks
                .filter((s) => !date || s.date === date)
                .map((s) => (
                  <div
                    key={s.timeslotId}
                    className="flex justify-between border-b p-2"
                  >
                    <span>
  {s.date} | {s.startTime?.slice(0, 5) ?? s.timeslot}
  {" – "}
  {s.endTime?.slice(0, 5) ?? "—"}
</span>

                    <button
                      className={secondary}
                      disabled={busy}
                      onClick={() =>
                        changeBlock(s.timeslotId, "DELETE")
                      }
                    >
                      Unblock
                    </button>
                  </div>
                ))}
            </>
          )}

          {/* Operation error message */}
          {message && (
            <p role="alert" className="text-red-700">
              {message}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
