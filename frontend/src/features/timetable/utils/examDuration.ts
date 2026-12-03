export const MIN_EXAM_DURATION = 30;
export const MAX_EXAM_DURATION = 270;

export const HOUR_OPTIONS = [0, 1, 2, 3, 4];
export const MINUTE_OPTIONS = [0, 30];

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

// Validate exam duration
export function isValidExamDuration(
  totalMinutes: number
): boolean {
  return (
    Number.isInteger(totalMinutes) &&
    totalMinutes >= MIN_EXAM_DURATION &&
    totalMinutes <= MAX_EXAM_DURATION &&
    totalMinutes % 30 === 0
  );
}

// Format duration for display
export function formatExamDuration(
  totalMinutes: number
): string {
  const { hours, minutes } = splitDuration(totalMinutes);

  return `${hours}h ${minutes}m`;
}