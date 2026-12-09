// "1" or "1 (2025/2026)" -> "Semester 1". The academic year is already chosen on the page,
// so the year the backend adds to the name is left out.
export function formatSemesterName(semesterName: string): string {
  const name = semesterName.replace(/\s*\(\d{4}\/\d{4}\)\s*$/, "").trim();
  return /^semester\b/i.test(name) ? name : `Semester ${name}`.trim();
}
