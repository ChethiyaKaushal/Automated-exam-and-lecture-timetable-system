import Image from "next/image";
import { Fragment, useState } from "react";
import type { ScheduledExam } from "../types";
import { examHeading, examMonth } from "../utils/examHeading";
import { HEADING_LINES, PAGE_LINES, printPages, type PrintRow } from "../utils/printPages";
import { dateLabel, groupExams, timeLabel } from "./ExamTimetableSheet";

const field = "mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2.5 text-sm font-normal";
const cell = "border border-black px-1.5 py-0.5 align-middle";
// The page size, margin and columns are inline styles: they also hold when the browser still has older CSS.
const PAGE_STYLE = { height: "calc(100vh - 2px)", padding: "9mm" };
const COLUMNS = ["11%", "17%", "10%", "8%", "12%", "42%"];
// About this many characters of a module name fit on one line.
const NAME_LINE = 52;

// 9:00 a.m. -> 9.00 a.m., as on the faculty's printed timetables.
const printTime = (time: string) => timeLabel(time).replace(":", ".");

/**
 * Export of one saved timetable: a box to complete the heading, and the sheet that is seen on paper only.
 * The browser's print window saves it as a PDF.
 */
export function ExamTimetableExport({ open, exams, semesterNames, startDate, onClose }: {
  open: boolean;
  exams: ScheduledExam[];
  semesterNames: string[];
  startDate: string;
  onClose: () => void;
}) {
  // Student batches are not in the database, so they are typed here.
  const [batches, setBatches] = useState("");
  const [typedHeading, setTypedHeading] = useState<string | null>(null);
  const heading = typedHeading ?? examHeading(semesterNames, batches, startDate);

  function print() {
    // The browser offers the page title as the PDF's file name.
    const title = document.title;
    document.title = `Exam timetable - ${examMonth(startDate)}`;
    window.addEventListener("afterprint", () => { document.title = title; }, { once: true });
    window.print();
  }

  return <>
    {open && <section aria-label="Export PDF" className="space-y-4 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6 print:hidden">
      <h2 className="text-lg font-bold text-[#4b2a0a]">Export PDF</h2>
      <label className="block max-w-sm text-sm font-semibold">Batches (optional)
        <input className={field} value={batches} placeholder="27,26,25,24,23"
          onChange={event => { setBatches(event.target.value); setTypedHeading(null); }} />
      </label>
      <label className="block text-sm font-semibold">Heading
        <input className={field} value={heading} onChange={event => setTypedHeading(event.target.value)} />
      </label>
      <p className="text-xs text-[#7a4a1d]">In the print window, choose &ldquo;Save as PDF&rdquo; as the printer.</p>
      <div className="flex flex-wrap gap-3">
        <button type="button" onClick={print} className="rounded-xl bg-[#4b2a0a] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#633a12]">Print / Save as PDF</button>
        <button type="button" onClick={onClose} className="rounded-xl border border-[#d9c59f] px-4 py-2.5 text-sm font-semibold text-[#4b2a0a]">Close</button>
      </div>
    </section>}
    <PrintSheet exams={exams} heading={heading} />
  </>;
}

const examName = (exam: ScheduledExam) =>
  exam.moduleName + (exam.curriculum && ` (${exam.curriculum})`) + (exam.part != null ? ` - Part ${exam.part}` : "");

const lineCount = (rows: PrintRow<ScheduledExam>[]) => rows.reduce((sum, row) => sum + row.lines, 0);

/**
 * The sheet for paper. Each page is laid out here and not by the browser, so that the table fills the whole
 * page, also when a day goes on to the next page (its date and time are then printed again).
 */
function PrintSheet({ exams, heading }: { exams: ScheduledExam[]; heading: string }) {
  const rows = Array.from(groupExams(exams)).flatMap(([date, sessions]) =>
    Array.from(sessions).flatMap(([session, sessionExams]) => sessionExams.map(exam => ({
      date, session, item: exam,
      lines: Math.max(1, exam.venues.length, Math.ceil(examName(exam).length / NAME_LINE)),
    }))));
  const pages = printPages(rows);

  // mb-0: the space the page puts between its sections would add an empty last page.
  return <div className="mb-0 hidden font-['Times_New_Roman',Times,serif] text-black print:block">
    {pages.map((page, index) => {
      // A short last page keeps its normal row height.
      const full = lineCount(page) + (index === 0 ? HEADING_LINES : 0) >= PAGE_LINES * 0.6;
      const breakAfter = index < pages.length - 1 ? "page" : "auto";
      return <div key={index} className="flex flex-col overflow-hidden" style={{ ...PAGE_STYLE, breakAfter }}>
        {index === 0 && <header className="mb-1 flex items-start gap-4 pl-12">
          <Image src="/images/university%20logo-%20black%20and%20white.png" alt="" width={159} height={225}
            unoptimized loading="eager" className="h-28 w-auto" />
          <div className="leading-snug">
            <p className="text-2xl">University of Ruhuna</p>
            <p className="text-2xl">Faculty of Engineering</p>
            <p className="text-lg leading-tight">{heading}</p>
            <p className="text-sm tracking-[0.25em]">TIMETABLE</p>
          </div>
        </header>}
        <div className="min-h-0 flex-1"><PageTable rows={page} full={full} /></div>
      </div>;
    })}
  </div>;
}

function PageTable({ rows, full }: { rows: PrintRow<ScheduledExam>[]; full: boolean }) {
  return <table className={"w-full table-fixed border-collapse text-xs leading-tight" + (full ? " h-full" : "")}>
    <colgroup>{COLUMNS.map((width, index) => <col key={index} style={{ width }} />)}</colgroup>
    <thead>
      <tr>
        <th scope="col" className={cell + " font-normal"}>DATE</th>
        <th scope="col" className={cell + " font-normal"}>TIME</th>
        <th scope="col" className={cell + " font-normal"}>MODULE NO.</th>
        <th scope="col" className={cell + " font-normal"}>STU. COUNT</th>
        <th scope="col" className={cell + " font-normal"}>VENUE</th>
        <th scope="col" className={cell + " font-normal"}>MODULE NAME</th>
      </tr>
    </thead>
    <tbody>
      {rows.map((row, index) => {
        const { item: exam, date, session } = row;
        const newDay = rows[index - 1]?.date !== date;
        const newSession = newDay || rows[index - 1]?.session !== session;
        // One table row per venue, so that all lines of the page get the same height.
        const span = (same: PrintRow<ScheduledExam>[]) =>
          same.reduce((sum, other) => sum + Math.max(1, other.item.venues.length), 0);
        const venueRows = Math.max(1, exam.venues.length);
        return <Fragment key={exam.requirementId + "-" + (exam.part ?? 0)}>
          {Array.from({ length: venueRows }, (_, line) => <tr key={line}>
            {line === 0 && <>
              {newDay && <th scope="rowgroup" rowSpan={span(rows.filter(other => other.date === date))} className={cell + " text-center font-normal"}>{dateLabel(date)}</th>}
              {newSession && <td rowSpan={span(rows.filter(other => other.date === date && other.session === session))} className={cell + " text-center"}>{printTime(exam.startTime)} - {printTime(exam.endTime)}</td>}
              <td rowSpan={venueRows} className={cell}>{exam.moduleCode}</td>
              <td rowSpan={venueRows} className={cell + " text-center"}>{String(exam.studentCount).padStart(2, "0")}</td>
            </>}
            <td className={cell}>{exam.venues[line]?.venueName}{venueRows > 1 && ` - ${exam.venues[line].allocatedCount}`}</td>
            {line === 0 && <td rowSpan={venueRows} className={cell}>{examName(exam)}</td>}
          </tr>)}
        </Fragment>;
      })}
    </tbody>
  </table>;
}
