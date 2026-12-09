"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";

import UnavailabilityModal from "@/features/venues/components/UnavailabilityModal";
import VenueDayCalendar, {
    localDate,
} from "@/features/venues/components/VenueDayCalendar";
import VenueDaySlots from "@/features/venues/components/VenueDaySlots";
import { useVenue } from "@/features/venues/useVenue";
import { venueRequest, venueStyles } from "@/features/venues/venueRequest";
import { venueDayApi, type VenueDay } from "@/features/timetable/venueApi";

type AddPeriod = { date: string; start?: string; end?: string };

export default function VenueAvailabilityPage({
                                                  params,
                                              }: {
    params: Promise<{ venueId: string }>;
}) {
    const { venueId: param } = use(params);
    const { venueId, venue, error: venueError, loading: venueLoading } =
        useVenue(param);

    const [date, setDate] = useState(() => localDate(new Date()));
    const [calendarKey, setCalendarKey] = useState(0);
    const [result, setResult] = useState<VenueDay | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [busySlot, setBusySlot] = useState<number | null>(null);
    const [revision, setRevision] = useState(0);
    const [adding, setAdding] = useState<AddPeriod | null>(null);

    useEffect(() => {
        if (venueId === null) return;

        const controller = new AbortController();

        venueDayApi
            .day(venueId, date, controller.signal)
            .then((data) => {
                if (!controller.signal.aborted) setResult(data);
            })
            .catch((e) => {
                if (!controller.signal.aborted) {
                    setResult(null);
                    setError(String(e));
                }
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false);
            });

        return () => controller.abort();
    }, [venueId, date, revision]);

    function reload() {
        setLoading(true);
        setRevision((n) => n + 1);
    }

    // Make a blocked period available again, one slot after another
    async function unblock(slotIds: number[]) {
        if (
            venueId === null ||
            busySlot !== null ||
            loading ||
            result?.date !== date ||
            date < localDate(new Date())
        )
            return;

        if (!slotIds.length) return;

        setBusySlot(slotIds[0]);
        setError("");

        try {
            for (const slotId of slotIds) {
                await venueRequest(`/${venueId}/blocks/${slotId}`, "DELETE");
            }
        } catch (e) {
            setError(e instanceof Error ? e.message : String(e));
        } finally {
            reload();
            setBusySlot(null);
        }
    }

    const { button, secondary } = venueStyles;
    const isPast = date < localDate(new Date());

    return (
        <section className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
            {/* Page header with the small calendar at the top right */}
            <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[#ebdcb9] pb-5">
                <div>
                    <Link href="/admin/venues" className={`${secondary} inline-block`}>
                        ← Back to venues
                    </Link>

                    <p className="mt-4 text-xs font-bold uppercase tracking-widest text-[#916528]">
                        Venue availability
                    </p>

                    <h1 className="mt-2 text-3xl font-bold text-[#4b2a0a]">
                        {venue?.venueName ?? "Venue"}
                    </h1>

                    <p className="mt-2 text-sm text-[#7a4a1d]">
                        Available and unavailable time slots for the selected date.
                    </p>

                    {venueId !== null && !venueError && (
                        <button
                            className={`${button} mt-4`}
                            disabled={isPast || busySlot !== null}
                            title={isPast ? "Past date — view only." : undefined}
                            onClick={() => setAdding({ date })}
                        >
                            + Add Unavailability
                        </button>
                    )}
                </div>

                {venueId !== null && !venueError && (
                    <div className="w-full sm:w-72">
                        <VenueDayCalendar
                            key={calendarKey}
                            compact
                            selectedDate={date}
                            onSelectDate={(next) => {
                                if (busySlot !== null || next === date) return;
                                setError("");
                                setResult(null);
                                setLoading(true);
                                setDate(next);
                            }}
                        />
                    </div>
                )}
            </header>

            {venueLoading && (
                <p className="text-sm text-gray-500">Loading venue...</p>
            )}

            {venueError && (
                <p role="alert" className="text-red-700">
                    {venueError}
                </p>
            )}

            {venueId !== null && !venueError && (
                <VenueDaySlots
                    day={result?.date === date ? result : null}
                    loading={loading}
                    error={error}
                    busySlot={busySlot}
                    onBlock={(slotId) => {
                        const slot = result?.slots.find((s) => s.slotId === slotId);
                        setAdding({ date, start: slot?.start, end: slot?.end });
                    }}
                    onUnblock={(slotIds) => void unblock(slotIds)}
                />
            )}

            {/* Add unavailability popup */}
            {adding && venueId !== null && (
                <UnavailabilityModal
                    venueId={venueId}
                    date={adding.date}
                    start={adding.start}
                    end={adding.end}
                    onClose={() => setAdding(null)}
                    onSaved={(savedDate) => {
                        setAdding(null);
                        setError("");
                        if (savedDate !== date) {
                            // Show the date that was just changed
                            setResult(null);
                            setLoading(true);
                            setDate(savedDate);
                            setCalendarKey((k) => k + 1);
                        } else {
                            reload();
                        }
                    }}
                />
            )}
        </section>
    );
}