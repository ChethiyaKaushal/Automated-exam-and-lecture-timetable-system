"use client";

import { useState } from "react";
import {
    validateVenueForm,
    type VenueForm,
} from "@/features/timetable/utils/venueValidation";
import {
    emptyVenueForm,
    formToPayload,
    venueRequest,
    venueStyles,
    venueToForm,
    type Venue,
} from "../venueRequest";
import VenueDetailsForm from "./VenueDetailsForm";
import VenueModal from "./VenueModal";

type Props = {
    venue?: Venue | null;
    onClose: () => void;
    onSaved: (venue: Venue) => void;
};

// Add Venue (no venue) or Edit Venue (with venue) popup.
export default function VenueFormModal({ venue, onClose, onSaved }: Props) {
    const [form, setForm] = useState<VenueForm>(() =>
        venue ? venueToForm(venue) : emptyVenueForm
    );
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [message, setMessage] = useState("");
    const [busy, setBusy] = useState(false);

    // Validate and save venue
    async function save(e: React.FormEvent) {
        e.preventDefault();

        const err = validateVenueForm(form);
        setErrors(err);

        if (Object.keys(err).length > 0) {
            return;
        }

        setBusy(true);
        setMessage("");

        try {
            const saved = await venueRequest<Venue>(
                venue ? `/${venue.venueId}` : "",
                venue ? "PUT" : "POST",
                formToPayload(form)
            );

            onSaved(saved);
        } catch (e) {
            setMessage(String(e));
        } finally {
            setBusy(false);
        }
    }

    return (
        <VenueModal
            title={venue ? "Edit venue" : "Add venue"}
            busy={busy}
            onClose={onClose}
        >
            <form onSubmit={save} noValidate>
                <VenueDetailsForm
                    form={form}
                    errors={errors}
                    onChange={(next, field) => {
                        setForm(next);
                        setErrors({ ...errors, [field]: "" });
                    }}
                >
                    {/* Form buttons */}
                    <div className="flex gap-3 sm:col-span-2">
                        <button className={venueStyles.button} disabled={busy}>
                            {venue ? "Update venue" : "Save venue"}
                        </button>

                        <button
                            type="button"
                            className={venueStyles.secondary}
                            disabled={busy}
                            onClick={onClose}
                        >
                            Cancel
                        </button>
                    </div>
                </VenueDetailsForm>
            </form>

            {/* Operation error message */}
            {message && (
                <p role="alert" className="text-red-700">
                    {message}
                </p>
            )}
        </VenueModal>
    );
}