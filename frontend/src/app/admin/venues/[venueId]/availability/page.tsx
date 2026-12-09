import { Suspense } from "react";
import VenueAvailabilityPage from "@/app/_pages/admin/VenueAvailabilityPage";

// The venue id is only known at request time: render this route on
// request (the admin sidebar reads the pathname) and stream the page in.
export const instant = false;

export default function Page({
                                 params,
                             }: {
    params: Promise<{ venueId: string }>;
}) {
    return (
        <Suspense fallback={null}>
            <VenueAvailabilityPage params={params} />
        </Suspense>
    );
}