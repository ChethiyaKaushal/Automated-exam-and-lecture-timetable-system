"use client";

import { useRef, useState } from "react";
import { errorMessages } from "@/features/timetable/api";
import { ExamTimetableSheet } from "@/features/timetable/components/ExamTimetableSheet";
import type { TimetableTarget } from "@/features/timetable/components/useTimetableDrag";
import { examApi, rejectedReview } from "@/features/timetable/examApi";
import type { Assignment, Preview, ReviewIssue, ScheduledExam, Timeslot } from "@/features/timetable/types";

const panel = "space-y-4 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6";
const field = "mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2.5 text-sm";
const secondary = "rounded-xl border border-[#d9c59f] px-4 py-2.5 text-sm font-semibold text-[#4b2a0a] disabled:opacity-50";

/**
 * The exam timetable table with its manual edits (move and swap). Used by the Result tab of the timetable
 * setup (a solver result that is not saved yet) and by the exam timetable page (a saved draft).
 * A change is checked with the solver's rules (POST /review) and only applied when it is valid; the parent
 * gets the new timetable through onPreviewChange and decides how to save it.
 */
export function ExamTimetableEditor({
  periodId, slots, preview, editable, disabled = false, onPreviewChange,
}: {
  periodId: number;
  slots: Timeslot[];
  preview: Preview;
  editable: boolean;
  // The parent is saving or publishing.
  disabled?: boolean;
  onPreviewChange: (next: Preview) => void;
}) {
  const [issues, setIssues] = useState<ReviewIssue[] | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [examId, setExamId] = useState("");
  const [slotId, setSlotId] = useState("");
  const [pickedExam, setPickedExam] = useState<number | null>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const inFlight = useRef(false);
  const locked = busy || disabled;

  function revealFeedback() {
    requestAnimationFrame(() => feedback.current?.scrollIntoView({ block: "nearest" }));
  }

  async function checkEdit(assignments: Assignment[]) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setErrors([]);
    setIssues(null);
    setNotice("");
    try {
      const review = await examApi.review(periodId, assignments);
      if (!review.valid && preview.review.valid) {
        setIssues(review.issues);
        setNotice("Couldn’t apply this change. Your timetable stays as it was.");
        revealFeedback();
        return;
      }
      onPreviewChange({ assignments, review });
      setNotice(review.valid ? "Change applied. Keep editing, then save when you’re ready." : "Review the remaining problems before saving.");
      if (!review.valid) revealFeedback();
    } catch (error) {
      const review = rejectedReview(error);
      if (review?.issues.length) setIssues(review.issues);
      else setErrors(errorMessages(error));
      revealFeedback();
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function pickExam(id: number | null) {
    setPickedExam(id);
    if (id !== null) setExamId(String(id));
  }

  function applyChange(source: number, destination: TimetableTarget) {
    if (!editable || inFlight.current) return;
    const first = preview.assignments.find(item => item.requirementId === source);
    const second = destination.kind === "swap"
      ? preview.assignments.find(item => item.requirementId === destination.id) : undefined;
    const nextStart = destination.kind === "move" ? destination.id : second?.startTimeslotId;
    if (!first || nextStart == null || (second && first.startTimeslotId === null)) return;
    setExamId(String(source));
    setPickedExam(null);
    if (destination.kind === "move") setSlotId(String(destination.id));
    if (first.startTimeslotId === nextStart) {
      setIssues(null);
      setErrors([]);
      setNotice(second ? "These exams already start at the same time." : "This exam is already at that time.");
      return;
    }
    // Let the validator choose suitable rooms at the new time for each edited exam. A split drawing exam is
    // sent with one start only (all its parts are replaced); the review places its second part that day.
    const moved = new Map<number, number | null>([[source, nextStart]]);
    if (second) moved.set(second.requirementId, first.startTimeslotId);
    const assignments: Assignment[] = [];
    for (const item of preview.assignments) {
      if (!moved.has(item.requirementId)) assignments.push(item);
      else if (!assignments.some(done => done.requirementId === item.requirementId && moved.has(done.requirementId)))
        assignments.push({ requirementId: item.requirementId, startTimeslotId: moved.get(item.requirementId) ?? null });
    }
    void checkEdit(assignments);
  }

  const labels = new Map(preview.review.exams.map(exam => [exam.requirementId, `${exam.moduleCode} · ${exam.moduleName}${exam.curriculum ? ` (${exam.curriculum})` : ""}`]));
  // One option per exam: both parts of a split drawing exam move together.
  const options = preview.assignments
    .filter((item, index, all) => all.findIndex(other => other.requirementId === item.requirementId) === index)
    .map(item => ({ ...item, label: labels.get(item.requirementId) ?? `Unscheduled exam #${item.requirementId}` }));
  const selected = options.find(item => item.requirementId === Number(examId));

  return <>
    {editable ? <section className={panel}>
      <h2 className="text-lg font-bold text-[#4b2a0a]">Edit exam times</h2>
      <fieldset disabled={locked} className="grid gap-4 lg:grid-cols-2">
        <label className="text-sm font-semibold">Exam
          <select className={field} value={examId} onChange={event => { setExamId(event.target.value); setPickedExam(null); }}>
            <option value="">Choose an exam</option>
            {options.map(item => <option key={item.requirementId} value={item.requirementId}>{item.label}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold">New time
          <select className={field} value={slotId} onChange={event => setSlotId(event.target.value)}>
            <option value="">Choose a date and time</option>
            {slots.map(slot => <option key={slot.id} value={slot.id}>{slot.date} at {slot.time}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-2 lg:col-span-2">
          <button type="button" className={secondary} disabled={!selected || !slotId || selected.startTimeslotId === Number(slotId)} onClick={() => applyChange(Number(examId), { kind: "move", id: Number(slotId) })}>Check move</button>
          {busy && <span role="status" className="text-sm text-slate-600">Checking...</span>}
        </div>
      </fieldset>
      <div ref={feedback} className="scroll-mt-24 space-y-2 empty:hidden">
        {notice && <p role="status" className="rounded-lg bg-[#fbf7ee] px-3 py-2 text-sm text-[#4b2a0a]">{notice}</p>}
        <TimetableIssues title="Edit feedback" messages={errors} issues={issues ?? preview.review.issues} exams={preview.review.exams} />
      </div>
    </section> : <TimetableIssues title="Review notes" messages={[]} issues={preview.review.issues} exams={preview.review.exams} />}
    <ExamTimetableSheet
      exams={preview.review.exams}
      slots={slots}
      selectedExam={pickedExam}
      busy={locked}
      readOnly={!editable}
      onDrop={applyChange}
      onPick={pickExam}
    />
  </>;
}

export function issueMessage(issue: ReviewIssue, exams: ScheduledExam[]) {
  const affected = issue.requirementIds.map(id => exams.find(exam => exam.requirementId === id));
  const labels = affected.flatMap(exam => exam ? [exam.moduleCode + (exam.curriculum ? " (" + exam.curriculum + ")" : "")] : []);
  const exam = labels[0] ?? "This exam";
  switch (issue.code) {
    case "EXAM_DOES_NOT_FIT":
      return exam + " won’t fit at that start time. Choose an earlier time or another day so the full exam fits before the break or closing time.";
    case "STUDENT_OR_GROUP_CLASH":
      return labels.length === 2 ? "Some students need to sit both " + labels.join(" and ") + ". Choose times that don’t overlap." : issue.description;
    case "PROPER_SAME_DAY":
      return labels.length === 2 ? "Students take both " + labels.join(" and ") + " as proper modules, so they must be on different days." : issue.description;
    case "ADJACENT_DAYS":
      return labels.length === 2 ? labels.join(" and ") + " share proper students and are on consecutive days. Consider leaving a day between them." : issue.description;
    case "SAME_DAY_WORKLOAD":
      return labels.length === 2 ? "Some students have both " + labels.join(" and ") + " on the same day. Consider moving one to another day." : issue.description;
    case "VENUES_UNAVAILABLE":
      return "There aren’t enough free seats for " + (labels[0] ?? "this exam") + " at that time. Choose another time or day.";
    case "INSUFFICIENT_VENUE_CAPACITY":
      return "The assigned halls don’t have enough seats for " + (labels[0] ?? "this exam") + ". Choose another time with more room.";
    case "STUDENT_CLASHES_UNVERIFIED":
      return "Student lists are incomplete. Check any reported repeat-student clashes before saving.";
    case "INVALID_VENUE_SELECTION":
      return "The rooms assigned to " + (labels[0] ?? "this exam") + " could not be used. Move the exam to choose rooms again.";
    default:
      return issue.description;
  }
}

export function TimetableIssues({ title = "Edit feedback", messages, issues, exams = [] }: {
  title?: string; messages: string[]; issues: ReviewIssue[]; exams?: ScheduledExam[];
}) {
  if (!messages.length && !issues.length) return null;
  return <section role={messages.length || issues.some(issue => issue.severity === "ERROR") ? "alert" : "status"} className="space-y-2 rounded-xl border border-[#ebdcb9] bg-white p-3">
    <h2 className="text-lg font-bold text-[#4b2a0a]">{title}</h2>
    <ul className="space-y-2 text-sm">
      {messages.map(message => <li key={message} className="rounded-lg bg-rose-50 px-3 py-2 text-rose-900">{message}</li>)}
      {issues.map((issue, index) => <li key={`${issue.code}-${index}`} className={`rounded-lg px-3 py-2 ${issue.severity === "ERROR" ? "bg-rose-50 text-rose-900" : "bg-amber-50 text-amber-900"}`}>
        <strong>{issue.severity === "ERROR" ? "Problem" : "Review"}</strong><p>{issueMessage(issue, exams)}</p>
      </li>)}
    </ul>
  </section>;
}
