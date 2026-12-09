import { Suspense } from "react";
import VenueViewPage from "@/app/_pages/admin/VenueViewPage";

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
            <VenueViewPage params={params} />
        </Suspense>
    );
}