"use client";

import { useEffect, useState } from "react";
import { venueRequest, type Venue } from "./venueRequest";

// Load one venue for the View and Availability pages.
export function useVenue(venueIdParam: string) {
    const venueId = /^[1-9]\d*$/.test(venueIdParam)
        ? Number(venueIdParam)
        : null;

    const [venue, setVenue] = useState<Venue | null>(null);
    const [error, setError] = useState(
        venueId === null ? "Venue not found." : ""
    );
    const [loading, setLoading] = useState(venueId !== null);

    useEffect(() => {
        if (venueId === null) return;

        let cancelled = false;

        venueRequest<Venue>(`/${venueId}`)
            .then((data) => {
                if (!cancelled) setVenue(data);
            })
            .catch((e) => {
                if (!cancelled) setError(String(e));
            })
            .finally(() => {
                if (!cancelled) setLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, [venueId]);

    return { venueId, venue, setVenue, error, loading };
}
