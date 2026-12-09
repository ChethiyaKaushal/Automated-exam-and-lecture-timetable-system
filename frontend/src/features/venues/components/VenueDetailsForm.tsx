"use client";

import type { VenueForm } from "@/features/timetable/utils/venueValidation";
import { venueStyles, venueTypes } from "../venueRequest";

type Props = {
    form: VenueForm;
    errors?: Record<string, string>;
    readOnly?: boolean;
    onChange?: (form: VenueForm, field: keyof VenueForm) => void;
    children?: React.ReactNode;
};

const fields = [
    ["venueName", "Venue name"],
    ["lectureCapacity", "Lecture capacity"],
    ["examCapacity", "Exam capacity (optional)"],
    ["priority", "Priority"],
] as const;

// Venue fields shared by the View page and the Add / Edit popups,
// so both use the same layout and styling.
export default function VenueDetailsForm({
                                             form,
                                             errors = {},
                                             readOnly = false,
                                             onChange,
                                             children,
                                         }: Props) {
    const { input } = venueStyles;

    function set<K extends keyof VenueForm>(k: K, value: VenueForm[K]) {
        onChange?.({ ...form, [k]: value }, k);
    }

    return (
        <div className="grid gap-5 sm:grid-cols-2">
            {fields.map(([k, label]) => (
                <label key={k} className="block text-sm font-semibold">
                    {label}

                    <input
                        className={`${input} ${errors[k] ? "border-red-600" : ""}`}
                        aria-invalid={!!errors[k]}
                        readOnly={readOnly}
                        value={readOnly && k === "examCapacity" && !form[k] ? "—" : form[k]}
                        onChange={(e) => set(k, e.target.value)}
                    />

                    {errors[k] && (
                        <span role="alert" className="block text-sm text-red-700">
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
                    disabled={readOnly}
                    value={form.venueType}
                    onChange={(e) => set("venueType", e.target.value)}
                >
                    {venueTypes.map((t) => (
                        <option key={t}>{t}</option>
                    ))}
                </select>
            </label>

            {/* Exam availability checkbox */}
            <label className="block text-sm font-semibold">
                <input
                    className="mr-2 accent-[#4b2a0a]"
                    type="checkbox"
                    disabled={readOnly}
                    checked={form.isAvailableForExams}
                    onChange={(e) => set("isAvailableForExams", e.target.checked)}
                />
                Available for exams
            </label>

            {children}
        </div>
    );
}