"use client";

import { useEffect, useState } from "react";
import {
    venueDayApi,
    type VenueDaySlot,
} from "@/features/timetable/venueApi";
import { venueRequest, venueStyles } from "../venueRequest";
import { localDate } from "./VenueDayCalendar";
import VenueModal from "./VenueModal";

type Props = {
    venueId: number;
    date: string;
    start?: string;
    end?: string;
    onClose: () => void;
    onSaved: (date: string) => void;
};

type Form = {
    date: string;
    start: string;
    end: string;
};

// Popup that marks a period of one date as unavailable for a venue.
export default function UnavailabilityModal({
                                                venueId,
                                                date,
                                                start = "",
                                                end = "",
                                                onClose,
                                                onSaved,
                                            }: Props) {
    const [form, setForm] = useState<Form>({
        date,
        start,
        end,
    });
    const [slots, setSlots] = useState<VenueDaySlot[]>([]);
    const [loadedDate, setLoadedDate] = useState("");
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);

    const today = localDate(new Date());

    // Load the time slots of the chosen date for the From / To lists
    useEffect(() => {
        if (!form.date) return;

        const controller = new AbortController();

        venueDayApi
            .day(venueId, form.date, controller.signal)
            .then((day) => {
                if (controller.signal.aborted) return;
                setSlots(day.slots);
                setLoadedDate(form.date);
                setForm((f) => ({
                    ...f,
                    start: day.slots.some((s) => s.start === f.start)
                        ? f.start
                        : day.slots[0]?.start ?? "",
                    end: day.slots.some((s) => s.end === f.end)
                        ? f.end
                        : day.slots[0]?.end ?? "",
                }));
            })
            .catch((e) => {
                if (controller.signal.aborted) return;
                setSlots([]);
                setLoadedDate(form.date);
                setMessage(e instanceof Error ? e.message : String(e));
            });

        return () => controller.abort();
    }, [venueId, form.date]);

    const loadingSlots = !!form.date && loadedDate !== form.date;

    function set<K extends keyof Form>(k: K, value: Form[K]) {
        setForm({ ...form, [k]: value });
        setErrors({ ...errors, [k]: "" });
    }

    function validate() {
        const err: Record<string, string> = {};

        if (!form.date || form.date < today) {
            err.date = "Choose today or a future date.";
        }
        if (!form.start || !form.end || form.start >= form.end) {
            err.end = "End time must be after start time.";
        }

        return err;
    }

    async function save(e: React.FormEvent) {
        e.preventDefault();

        const err = validate();
        setErrors(err);

        if (Object.keys(err).length > 0) return;

        setBusy(true);
        setMessage("");

        try {
            await venueRequest(`/${venueId}/blocks`, "POST", form);

            onSaved(form.date);
        } catch (e) {
            setMessage(String(e));
        } finally {
            setBusy(false);
        }
    }

    const { input, button, secondary } = venueStyles;

    const error = (k: string) =>
        errors[k] && (
            <span role="alert" className="block text-sm text-red-700">
        {errors[k]}
      </span>
        );

    return (
        <VenueModal title="Add unavailability" busy={busy} onClose={onClose}>
            <form
                onSubmit={save}
                noValidate
                className="grid gap-5 sm:grid-cols-2"
            >
                <label className="block text-sm font-semibold sm:col-span-2">
                    Date
                    <input
                        type="date"
                        min={today}
                        className={`${input} ${errors.date ? "border-red-600" : ""}`}
                        aria-invalid={!!errors.date}
                        value={form.date}
                        onChange={(e) => {
                            setMessage("");
                            set("date", e.target.value);
                        }}
                    />
                    {error("date")}
                </label>

                <label className="block text-sm font-semibold">
                    From
                    <select
                        className={input}
                        disabled={loadingSlots || !slots.length}
                        value={form.start}
                        onChange={(e) => set("start", e.target.value)}
                    >
                        {slots.map((s) => (
                            <option key={s.slotId} value={s.start}>
                                {s.start}
                            </option>
                        ))}
                    </select>
                </label>

                <label className="block text-sm font-semibold">
                    To
                    <select
                        className={`${input} ${errors.end ? "border-red-600" : ""}`}
                        aria-invalid={!!errors.end}
                        disabled={loadingSlots || !slots.length}
                        value={form.end}
                        onChange={(e) => set("end", e.target.value)}
                    >
                        {slots.map((s) => (
                            <option key={s.slotId} value={s.end}>
                                {s.end}
                            </option>
                        ))}
                    </select>
                    {error("end")}
                </label>

                {!loadingSlots && form.date && !slots.length && (
                    <p className="text-sm text-gray-500 sm:col-span-2">
                        No time slots for this date.
                    </p>
                )}

                <div className="flex gap-3 sm:col-span-2">
                    <button
                        className={button}
                        disabled={busy || loadingSlots || !slots.length}
                    >
                        Save unavailability
                    </button>

                    <button
                        type="button"
                        className={secondary}
                        disabled={busy}
                        onClick={onClose}
                    >
                        Cancel
                    </button>
                </div>
            </form>

            {message && (
                <p role="alert" className="text-red-700">
                    {message}
                </p>
            )}
        </VenueModal>
    );
}