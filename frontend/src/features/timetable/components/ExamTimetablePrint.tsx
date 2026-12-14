import Image from "next/image";
import { useState } from "react";
import type { ScheduledExam } from "../types";
import { examHeading, examMonth } from "../utils/examHeading";
import { dateLabel, groupExams, timeLabel } from "./ExamTimetableSheet";

const field = "mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2.5 text-sm font-normal";
const cell = "border border-black px-1.5 py-1 align-middle";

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

function PrintSheet({ exams, heading }: { exams: ScheduledExam[]; heading: string }) {
  return <div className="hidden font-['Times_New_Roman',Times,serif] text-black print:block">
    <header className="mb-1 flex items-start gap-4 pl-12">
      <Image src="/images/university%20logo-%20black%20and%20white.png" alt="" width={159} height={225}
        unoptimized loading="eager" className="h-28 w-auto" />
      <div className="leading-snug">
        <p className="text-2xl">University of Ruhuna</p>
        <p className="text-2xl">Faculty of Engineering</p>
        <p className="text-lg leading-tight">{heading}</p>
        <p className="text-sm tracking-[0.25em]">TIMETABLE</p>
      </div>
    </header>
    <table className="w-full table-fixed border-collapse text-[11px] leading-tight">
      <thead>
        <tr>
          <th scope="col" className={cell + " w-[11%] font-normal"}>DATE</th>
          <th scope="col" className={cell + " w-[16%] font-normal"}>TIME</th>
          <th scope="col" className={cell + " w-[10%] font-normal"}>MODULE NO.</th>
          <th scope="col" className={cell + " w-[8%] font-normal"}>STU. COUNT</th>
          <th scope="col" className={cell + " w-[15%] font-normal"}>VENUE</th>
          <th scope="col" className={cell + " font-normal"}>MODULE NAME</th>
        </tr>
      </thead>
      {Array.from(groupExams(exams), ([date, sessions]) => {
        const rows = [...sessions.values()];
        const dateRows = rows.reduce((count, session) => count + session.length, 0);
        return <tbody key={date}>
          {rows.flatMap((session, sessionIndex) => session.map((exam, index) =>
            <tr key={exam.requirementId + "-" + (exam.part ?? 0)} className="break-inside-avoid">
              {sessionIndex === 0 && index === 0 && <th scope="rowgroup" rowSpan={dateRows} className={cell + " text-center font-normal"}>{dateLabel(date)}</th>}
              {index === 0 && <td rowSpan={session.length} className={cell + " text-center"}>{printTime(exam.startTime)} - {printTime(exam.endTime)}</td>}
              <td className={cell}>{exam.moduleCode}</td>
              <td className={cell + " text-center"}>{String(exam.studentCount).padStart(2, "0")}</td>
              <td className="border border-black p-0">
                <ul className="divide-y divide-black">
                  {exam.venues.map(venue => <li key={venue.venueId} className="px-1.5 py-1">
                    {venue.venueName}{exam.venues.length > 1 && ` - ${venue.allocatedCount}`}
                  </li>)}
                </ul>
              </td>
              <td className={cell}>{exam.moduleName}{exam.curriculum && ` (${exam.curriculum})`}{exam.part != null && ` - Part ${exam.part}`}</td>
            </tr>))}
        </tbody>;
      })}
    </table>
  </div>;
}
