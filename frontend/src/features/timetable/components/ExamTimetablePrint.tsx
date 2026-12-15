import Image from "next/image";
import { Fragment, useState } from "react";
import type { ScheduledExam } from "../types";
import { examHeading, examMonth } from "../utils/examHeading";
import { HEADING_ROWS, orderByVenue, printPages, type PrintRow } from "../utils/printPages";
import { dateLabel, groupExams, timeLabel } from "./ExamTimetableSheet";

const field = "mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2.5 text-sm font-normal";
const cell = "border border-black px-1.5 py-0.5 align-middle";
// The margins, columns and row height are inline styles: they also hold when the browser still has older CSS.
// 1 cm on every side; a full page (PAGE_ROWS rows) ends 1 cm above the bottom of an A4 page.
const PAGE_STYLE = { padding: "10mm 10mm 0" };
// The same in every export, so all timetables look alike.
const ROW_MM = 7.48;
const ROW_STYLE = { height: `${ROW_MM}mm` };
const COLUMN_HEADINGS_MM = 10;
const HEADING_STYLE = { height: `${HEADING_ROWS * ROW_MM - COLUMN_HEADINGS_MM}mm` };
const COLUMNS = ["11%", "17%", "10%", "8%", "12%", "42%"];
// A module name longer than this takes two lines; smaller text keeps them inside the fixed row height.
const NAME_LINE = 58;
const LONG_NAME_STYLE = { fontSize: 10.5, lineHeight: 1.1 };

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

/**
 * The sheet for paper. Each page is laid out here and not by the browser, so that a day can go on to the next
 * page (its date and time are then printed again) and only the last page has free space.
 */
function PrintSheet({ exams, heading }: { exams: ScheduledExam[]; heading: string }) {
  const rows = Array.from(groupExams(exams)).flatMap(([date, sessions]) =>
    Array.from(sessions).flatMap(([session, sessionExams]) => orderByVenue(sessionExams).map(exam => ({
      date, session, item: exam,
      rows: Math.max(1, exam.venues.length),
    }))));
  const pages = printPages(rows);

  // mb-0: the space the page puts between its sections would add an empty last page.
  return <div className="mb-0 hidden font-['Times_New_Roman',Times,serif] text-black print:block">
    {pages.map((page, index) => {
      const breakAfter = index < pages.length - 1 ? "page" : "auto";
      return <div key={index} style={{ ...PAGE_STYLE, breakAfter }}>
        {index === 0 && <header className="flex items-start gap-4 pl-12" style={HEADING_STYLE}>
          <Image src="/images/university%20logo-%20black%20and%20white.png" alt="" width={159} height={225}
            unoptimized loading="eager" className="h-28 w-auto" />
          <div className="leading-snug">
            <p className="text-2xl">University of Ruhuna</p>
            <p className="text-2xl">Faculty of Engineering</p>
            <p className="text-lg leading-tight">{heading}</p>
            <p className="text-sm tracking-[0.25em]">TIMETABLE</p>
          </div>
        </header>}
        <PageTable rows={page} headings={index === 0} />
      </div>;
    })}
  </div>;
}

// The hall of an exam that is in one hall only. Such exams share one venue cell when they follow each other.
const onlyHall = (exam: ScheduledExam) => exam.venues.length === 1 ? exam.venues[0].venueId : null;

function PageTable({ rows, headings }: { rows: PrintRow<ScheduledExam>[]; headings: boolean }) {
  return <table className="w-full table-fixed border-collapse text-xs leading-tight">
    <colgroup>{COLUMNS.map((width, index) => <col key={index} style={{ width }} />)}</colgroup>
    {headings && <thead>
      <tr style={{ height: `${COLUMN_HEADINGS_MM}mm` }}>
        <th scope="col" className={cell + " font-normal"}>DATE</th>
        <th scope="col" className={cell + " font-normal"}>TIME</th>
        <th scope="col" className={cell + " font-normal"}>MODULE NO.</th>
        <th scope="col" className={cell + " font-normal"}>STU. COUNT</th>
        <th scope="col" className={cell + " font-normal"}>VENUE</th>
        <th scope="col" className={cell + " font-normal"}>MODULE NAME</th>
      </tr>
    </thead>}
    <tbody>
      {rows.map((row, index) => {
        const { item: exam, date, session, rows: venueRows } = row;
        const newDay = rows[index - 1]?.date !== date;
        const newSession = newDay || rows[index - 1]?.session !== session;
        const span = (same: PrintRow<ScheduledExam>[]) => same.reduce((sum, other) => sum + other.rows, 0);
        const name = examName(exam);
        const hall = onlyHall(exam);
        const sameHall = (other?: PrintRow<ScheduledExam>) => hall !== null && other !== undefined
          && other.date === date && other.session === session && onlyHall(other.item) === hall;
        const newHall = !sameHall(rows[index - 1]);
        const hallRows = hall === null ? 1 : rows.filter(sameHall).length;
        return <Fragment key={exam.requirementId + "-" + (exam.part ?? 0)}>
          {Array.from({ length: venueRows }, (_, line) => <tr key={line} style={ROW_STYLE}>
            {line === 0 && <>
              {newDay && <th scope="rowgroup" rowSpan={span(rows.filter(other => other.date === date))} className={cell + " text-center font-normal"}>{dateLabel(date)}</th>}
              {newSession && <td rowSpan={span(rows.filter(other => other.date === date && other.session === session))} className={cell + " text-center"}>{printTime(exam.startTime)} - {printTime(exam.endTime)}</td>}
              <td rowSpan={venueRows} className={cell}>{exam.moduleCode}</td>
              <td rowSpan={venueRows} className={cell + " text-center"}>{String(exam.studentCount).padStart(2, "0")}</td>
            </>}
            {newHall && <td rowSpan={hallRows} className={cell}>{exam.venues[line]?.venueName}{venueRows > 1 && ` - ${exam.venues[line].allocatedCount}`}</td>}
            {line === 0 && <td rowSpan={venueRows} className={cell} style={name.length > NAME_LINE ? LONG_NAME_STYLE : undefined}>
              {exam.moduleName} <span style={{ whiteSpace: "nowrap" }}>{name.slice(exam.moduleName.length).trim()}</span>
            </td>}
          </tr>)}
        </Fragment>;
      })}
    </tbody>
  </table>;
}
