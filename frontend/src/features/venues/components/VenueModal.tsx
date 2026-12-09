"use client";

import { useEffect } from "react";
import { venueStyles } from "../venueRequest";

type Props = {
    title: string;
    busy?: boolean;
    onClose: () => void;
    children: React.ReactNode;
};

// Centered popup that keeps the venue panel styling.
export default function VenueModal({
                                       title,
                                       busy = false,
                                       onClose,
                                       children,
                                   }: Props) {
    useEffect(() => {
        function onKey(e: KeyboardEvent) {
            if (e.key === "Escape" && !busy) onClose();
        }

        document.addEventListener("keydown", onKey);
        const overflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";

        return () => {
            document.removeEventListener("keydown", onKey);
            document.body.style.overflow = overflow;
        };
    }, [busy, onClose]);

    return (
        <div
            className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
            onMouseDown={(e) => {
                if (e.target === e.currentTarget && !busy) onClose();
            }}
        >
            <div
                role="dialog"
                aria-modal="true"
                aria-label={title}
                className="max-h-[90vh] w-full max-w-2xl space-y-5 overflow-y-auto rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6"
            >
                <div className="flex items-center justify-between gap-3 border-b border-[#ebdcb9] pb-4">
                    <h2 className="text-lg font-bold capitalize text-[#4b2a0a]">
                        {title}
                    </h2>

                    <button
                        type="button"
                        className={venueStyles.secondary}
                        disabled={busy}
                        onClick={onClose}
                    >
                        Close
                    </button>
                </div>

                {children}
            </div>
        </div>
    );
}