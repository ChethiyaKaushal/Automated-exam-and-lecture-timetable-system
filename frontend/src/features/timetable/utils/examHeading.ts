// "2026-03-23" -> "March 2026"
export function examMonth(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
}

/**
 * The exam line of the printed timetable, e.g.
 * "End - Semester 1,2,3 (27,26,25 Batches) Examination in Engineering – March 2026".
 * Semester names come as "1 (2025/2026)" or "Semester 1"; only the number is printed.
 */
export function examHeading(semesterNames: string[], batches: string, startDate: string): string {
  const numbers = [...new Set(semesterNames.flatMap(name => name.match(/\d+/)?.[0] ?? []))]
    .sort((a, b) => Number(a) - Number(b));
  const semester = numbers.length ? `End - Semester ${numbers.join(",")}` : "End - Semester";
  const batch = batches.trim() ? ` (${batches.trim()} Batches)` : "";
  return `${semester}${batch} Examination in Engineering – ${examMonth(startDate)}`;
}
