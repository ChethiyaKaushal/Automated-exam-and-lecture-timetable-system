
export type VenueForm = {
  venueName: string;
  venueType: string;
  lectureCapacity: string;
  examCapacity: string;
  priority: string;
  isAvailableForExams: boolean;
};

export function validateVenueForm(
  form: VenueForm
): Record<string, string> {
  const errors: Record<string, string> = {};

  // Validate venue name
  if (
    !form.venueName.trim() ||
    form.venueName.length > 255
  ) {
    errors.venueName =
      "Enter a name (1–255 characters).";
  }

  // Validate numeric fields
  const numericFields = [
    "lectureCapacity",
    "examCapacity",
    "priority",
  ] as const;

  for (const field of numericFields) {
    const value = form[field];

    // Exam capacity is optional
    if (field === "examCapacity" && !value.trim()) {
      continue;
    }

    const number = Number(value);

    if (
      !value.trim() ||
      !Number.isInteger(number) ||
      number < 0 ||
      number > 2147483647
    ) {
      errors[field] =
        "Enter a valid non-negative whole number.";
    }
  }

  return errors;
}
