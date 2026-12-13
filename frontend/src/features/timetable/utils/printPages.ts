// The most table lines one printed page holds. A page with fewer lines is stretched to the full page.
export const PAGE_LINES = 40;
// The university heading on the first page takes the room of this many lines.
export const HEADING_LINES = 6;

/** One exam of the printed table: its day, its session and how many lines it needs (one per venue). */
export type PrintRow<T> = { date: string; session: string; lines: number; item: T };

/**
 * Splits the rows over as few pages as possible, with about the same number of lines on every page, so
 * no page is left half empty. An exam is never split, and a page rather ends with a day or a session.
 */
export function printPages<T>(rows: PrintRow<T>[]): PrintRow<T>[][] {
  if (!rows.length) return [];
  const total = HEADING_LINES + rows.reduce((sum, row) => sum + row.lines, 0);
  for (let pages = Math.ceil(total / PAGE_LINES); pages < rows.length; pages++) {
    const ends = pageEnds(rows, pages, total / pages);
    if (ends) return ends.map((end, index) => rows.slice(ends[index - 1] ?? 0, end));
  }
  return rows.map(row => [row]);
}

/** The row after the last one of each page for the most even split, or null when the pages cannot hold the rows. */
function pageEnds<T>(rows: PrintRow<T>[], pages: number, average: number): number[] | null {
  // best[i]: the cheapest way to put the first i rows on the pages so far.
  let best = new Map<number, { cost: number; ends: number[] }>([[0, { cost: 0, ends: [] }]]);
  for (let page = 0; page < pages; page++) {
    const next: typeof best = new Map();
    for (const [start, { cost, ends }] of best) {
      let used = page === 0 ? HEADING_LINES : 0;
      for (let end = start + 1; end <= rows.length; end++) {
        const last = rows[end - 1], after = rows[end];
        used += last.lines;
        if (used > PAGE_LINES) break;
        // Breaking inside a session costs as much as a page that is about 3 lines off the average.
        const breakCost = !after || after.date !== last.date ? 0 : after.session !== last.session ? 4 : 12;
        const sum = cost + (used - average) ** 2 + breakCost;
        if (sum < (next.get(end)?.cost ?? Infinity)) next.set(end, { cost: sum, ends: [...ends, end] });
      }
    }
    best = next;
  }
  return best.get(rows.length)?.ends ?? null;
}
