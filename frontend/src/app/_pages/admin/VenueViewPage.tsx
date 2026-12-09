"use client";

import Link from "next/link";
import { use, useState } from "react";

import VenueDetailsForm from "@/features/venues/components/VenueDetailsForm";
import VenueFormModal from "@/features/venues/components/VenueFormModal";
import { useVenue } from "@/features/venues/useVenue";
import { venueStyles, venueToForm } from "@/features/venues/venueRequest";

export default function VenueViewPage({
                                          params,
                                      }: {
    params: Promise<{ venueId: string }>;
}) {
    const { venueId: param } = use(params);
    const { venueId, venue, setVenue, error, loading } = useVenue(param);
    const [editing, setEditing] = useState(false);

    const { button, secondary } = venueStyles;

    return (
        <section className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
            {/* Page header */}
            <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#ebdcb9] pb-5">
                <div>
                    <Link href="/admin/venues" className={`${secondary} inline-block`}>
                        ← Back to venues
                    </Link>

                    <p className="mt-4 text-xs font-bold uppercase tracking-widest text-[#916528]">
                        Venue details
                    </p>

                    <h1 className="mt-2 text-3xl font-bold text-[#4b2a0a]">
                        {venue?.venueName ?? "Venue"}
                    </h1>

                    <p className="mt-2 text-sm text-[#7a4a1d]">
                        Seating capacities, priority and exam availability.
                    </p>
                </div>

                {venue && (
                    <div className="flex flex-wrap gap-3">
                        <Link
                            href={`/admin/venues/${venueId}/availability`}
                            className={`${secondary} py-3`}
                        >
                            Availability
                        </Link>

                        <button className={button} onClick={() => setEditing(true)}>
                            Edit
                        </button>
                    </div>
                )}
            </header>

            {loading && <p className="text-sm text-gray-500">Loading venue...</p>}

            {error && (
                <p role="alert" className="text-red-700">
                    {error}
                </p>
            )}

            {/* Venue details (same layout as the Edit popup) */}
            {venue && (
                <div className="rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6">
                    <VenueDetailsForm form={venueToForm(venue)} readOnly />
                </div>
            )}

            {/* Edit venue popup */}
            {editing && venue && (
                <VenueFormModal
                    venue={venue}
                    onClose={() => setEditing(false)}
                    onSaved={(saved) => {
                        setVenue(saved);
                        setEditing(false);
                    }}
                />
            )}
        </section>
    );
}