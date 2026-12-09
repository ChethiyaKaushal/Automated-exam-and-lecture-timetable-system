import type { Venue } from "@/features/timetable/venueApi";
import type { VenueForm } from "@/features/timetable/utils/venueValidation";

export type { Venue };

export const venueTypes = [
    "COMPUTER_CENTER",
    "LECTURE_HALL",
    "AUDITORIUM",
    "LECTURE_THEATRE",
    "DRAWING_OFFICE",
];

export const emptyVenueForm: VenueForm = {
    venueName: "",
    venueType: "LECTURE_HALL",
    lectureCapacity: "",
    examCapacity: "",
    priority: "1",
    isAvailableForExams: true,
};

// API communication (shared by the venue pages)
export async function venueRequest<T>(
    path = "",
    method = "GET",
    body?: unknown
): Promise<T> {
    const r = await fetch(`/api/venues${path}`, {
        method,
        cache: "no-store",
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

export function venueToForm(v: Venue): VenueForm {
    return {
        venueName: v.venueName,
        venueType: v.venueType,
        lectureCapacity: String(v.lectureCapacity),
        examCapacity:
            v.examCapacity === null ? "" : String(v.examCapacity),
        priority: String(v.priority),
        isAvailableForExams: v.isAvailableForExams,
    };
}

export function formToPayload(form: VenueForm) {
    return {
        ...form,
        lectureCapacity: Number(form.lectureCapacity),
        examCapacity: form.examCapacity.trim()
            ? Number(form.examCapacity)
            : null,
        priority: Number(form.priority),
    };
}

// UI styles (same classes as the venue dashboard)
export const venueStyles = {
    input:
        "mt-2 w-full rounded-xl border border-[#d9c59f] bg-white px-3 py-2.5 text-sm",
    button:
        "rounded-xl bg-[#4b2a0a] px-5 py-3 text-sm font-semibold text-white hover:bg-[#633a12] disabled:opacity-50",
    secondary:
        "rounded-xl border border-[#d9c59f] px-3 py-2 text-sm font-semibold text-[#4b2a0a] hover:bg-[#fbf7ee] disabled:opacity-50",
    danger:
        "rounded-xl border border-rose-200 px-3 py-2 text-sm font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50",
};