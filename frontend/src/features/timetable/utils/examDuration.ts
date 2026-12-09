export const MIN_EXAM_DURATION = 30;
export const MAX_EXAM_DURATION = 270;

// A module gets this duration when it is marked as having an exam.
export const DEFAULT_EXAM_DURATION = 180;

// Convert total minutes into hours and minutes
export function splitDuration(totalMinutes: number) {
  return {
    hours: Math.floor(totalMinutes / 60),
    minutes: totalMinutes % 60,
  };
}

// Convert hours and minutes into total minutes
export function toTotalMinutes(
  hours: number,
  minutes: number
): number {
  return hours * 60 + minutes;
}

// Validate exam duration: any whole number of minutes from 30 minutes to 4 hours 30 minutes
// (for example 45 minutes). The scheduler books whole 30-minute slots, rounding up.
export function isValidExamDuration(
  totalMinutes: number | null | undefined
): boolean {
  return (
    typeof totalMinutes === "number" &&
    Number.isInteger(totalMinutes) &&
    totalMinutes >= MIN_EXAM_DURATION &&
    totalMinutes <= MAX_EXAM_DURATION
  );
}

// Format duration for display
export function formatExamDuration(
  totalMinutes: number
): string {
  const { hours, minutes } = splitDuration(totalMinutes);

  return `${hours}h ${minutes}m`;
}
