// The table rows that fill one A4 page between its 1 cm margins. Every row has the same fixed height,
// in every exported timetable.
export const PAGE_ROWS = 37;
// The university heading and the column headings, on the first page only, take the room of this many rows.
export const HEADING_ROWS = 7;

/** One exam of the printed table: its day, its session and how many rows it needs (one per venue). */
export type PrintRow<T> = { date: string; session: string; rows: number; item: T };

/**
 * The order of the exams inside one session: first the exams split over many halls, then the others hall by hall,
 * so that the exams of one hall are together. Exams of the same hall keep their order.
 */
export function orderByVenue<T extends { venues: { venueName: string }[] }>(exams: T[]): T[] {
  const split = exams.filter(exam => exam.venues.length > 1);
  const single = exams.filter(exam => exam.venues.length <= 1);
  const hall = (exam: T) => exam.venues[0]?.venueName ?? "";
  return [...split, ...single.sort((a, b) => hall(a).localeCompare(hall(b)))];
}

/** Fills the pages one after the other, so only the last page has free space. An exam is never split. */
export function printPages<T>(exams: PrintRow<T>[]): PrintRow<T>[][] {
  const pages: PrintRow<T>[][] = [];
  let used = Infinity;
  for (const exam of exams) {
    if (used + exam.rows > PAGE_ROWS) {
      used = pages.length === 0 ? HEADING_ROWS : 0;
      pages.push([]);
    }
    pages[pages.length - 1].push(exam);
    used += exam.rows;
  }
  return pages;
}
