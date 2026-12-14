"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { errorMessages } from "@/features/timetable/api";
import { ExamTimetableEditor, TimetableIssues } from "@/features/timetable/components/ExamTimetableEditor";
import { ExamTimetableExport } from "@/features/timetable/components/ExamTimetablePrint";
import { examApi, rejectedReview, restorePreview, storePreview } from "@/features/timetable/examApi";
import type { DraftVersion, ExamPeriod, ExamSetup, Preview, ReviewIssue } from "@/features/timetable/types";

const panel = "space-y-4 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-6";
const field = "mt-1 w-full rounded-xl border border-[#d9c59f] bg-white p-2.5 text-sm";
const button = "rounded-xl bg-[#4b2a0a] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#633a12] disabled:opacity-50";
const secondary = "rounded-xl border border-[#d9c59f] px-4 py-2.5 text-sm font-semibold text-[#4b2a0a] disabled:opacity-50";
const periodLabel = (period: ExamPeriod) => period.name || `Exam period #${period.periodId}`;
const dashboardUrl = (periodId: number, draftId?: number) =>
  `/admin/exam-timetable?periodId=${periodId}${draftId ? `&draftId=${draftId}` : ""}`;

export default function ExamTimetablePage() {
  const router = useRouter();
  const query = useSearchParams();
  const requestedPeriod = Number(query.get("periodId"));
  const draftId = Number(query.get("draftId")) || undefined;
  const [periods, setPeriods] = useState<ExamPeriod[] | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    let active = true;
    examApi.periods().then(rows => { if (active) setPeriods(rows); })
      .catch(error => { if (active) setErrors(errorMessages(error)); });
    return () => { active = false; };
  }, []);

  const period = requestedPeriod ? periods?.find(item => item.periodId === requestedPeriod) : periods?.[0];

  return <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-8 print:max-w-none print:p-0">
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[#ebdcb9] pb-5 print:hidden">
      <h1 className="text-3xl font-bold text-[#4b2a0a]">Exam timetable</h1>
      <Link href="/admin/generate" className={secondary}>Timetable setup</Link>
    </header>
    {errors.length > 0 && <TimetableIssues messages={errors} issues={[]} />}
    {periods === null && !errors.length && <p role="status">Loading exam periods...</p>}
    {periods?.length === 0 && <p className={panel}>Create an exam period in Timetable Setup to get started.</p>}
    {Boolean(periods?.length) && <section className={`${panel} print:hidden`}>
      <label className="block max-w-xl text-sm font-semibold">Exam period
        <select className={field} value={period?.periodId ?? ""} onChange={event => router.push(dashboardUrl(Number(event.target.value)))}>
          {!period && <option value="" disabled>Choose an exam period</option>}
          {periods?.map(item => <option key={item.periodId} value={item.periodId}>{periodLabel(item)} · {item.start} to {item.end}</option>)}
        </select>
      </label>
    </section>}
    {period && <PeriodDashboard key={`${period.periodId}:${draftId ?? "working"}`} period={period} draftId={draftId} />}
  </div>;
}

function PeriodDashboard({ period, draftId }: { period: ExamPeriod; draftId?: number }) {
  const router = useRouter();
  const periodId = period.periodId;
  const [setup, setSetup] = useState<ExamSetup | null>(null);
  // The saved timetable as opened; preview is the one shown (with unsaved edits when editing).
  const [saved, setSaved] = useState<Preview | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [opened, setOpened] = useState<DraftVersion | null>(null);
  const [editing, setEditing] = useState(false);
  const [hasChanges, setHasChanges] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [issues, setIssues] = useState<ReviewIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);

  useEffect(() => {
    let active = true;
    async function load() {
      const data = await examApi.setup(periodId);
      if (!active) return;
      setSetup(data);
      const version = draftId ? data.drafts.find(draft => draft.id === draftId) : data.drafts[0];
      if (draftId && !version) throw new Error("That timetable could not be found for this exam period.");
      if (!version) return;
      const opened = await examApi.open(periodId, version.id);
      if (!active) return;
      setOpened(version);
      setSaved(opened);
      // Unsaved edits of this draft from before a page refresh.
      const working = restorePreview(periodId, version.id);
      setPreview(working ?? opened);
      setEditing(working !== null);
      setHasChanges(working !== null);
    }
    void load().catch(error => { if (active) setErrors(errorMessages(error)); });
    return () => { active = false; };
  }, [draftId, periodId]);

  async function action(run: () => Promise<void>) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setErrors([]);
    setIssues([]);
    setNotice("");
    try { await run(); }
    catch (error) {
      const review = rejectedReview(error);
      if (review?.issues.length) setIssues(review.issues);
      else setErrors(errorMessages(error));
    }
    finally { inFlight.current = false; setBusy(false); }
  }

  function edited(next: Preview) {
    setPreview(next);
    setHasChanges(true);
    if (opened) storePreview(periodId, next, opened.id);
  }

  function cancelEdit() {
    if (opened) storePreview(periodId, null, opened.id);
    setPreview(saved);
    setHasChanges(false);
    setEditing(false);
    setIssues([]);
    setNotice("");
  }

  // Saving the edits makes a new draft version; the one opened stays as it was.
  function saveChanges() {
    if (!preview || !preview.review.valid || !hasChanges) return;
    const assignments = preview.assignments;
    void action(async () => {
      const result = await examApi.save(periodId, assignments, true);
      if (opened) storePreview(periodId, null, opened.id);
      setHasChanges(false);
      setEditing(false);
      router.replace(dashboardUrl(periodId, result.timetableId));
    });
  }

  function publish() {
    if (!opened || opened.status === "PUBLISHED" || hasChanges) return;
    if (!window.confirm(`Publish version ${opened.version}? Students and lecturers will see this exam timetable,`
        + " and the timetable published before for this period will be archived.")) return;
    void action(async () => {
      const published = await examApi.publish(periodId, opened.id);
      const data = await examApi.setup(periodId);
      setSetup(data);
      setOpened({ ...opened, status: published.status });
      setNotice(`Version ${published.version} is published.`);
    });
  }

  const status = opened?.status ?? "DRAFT";

  return <>
    {!preview && <TimetableIssues messages={errors} issues={[]} />}
    {!setup && !errors.length && <p role="status">Loading timetable...</p>}
    {setup && <section className={`${panel} print:hidden`}>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          {preview && opened && <p className="text-sm font-semibold">
            Version {opened.version}{" "}
            <span className={`ml-1 rounded-full px-2 py-0.5 text-xs ${status === "PUBLISHED" ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-900"}`}>
              {status === "PUBLISHED" ? "Published" : "Draft"}
            </span>
            {hasChanges && <span className="ml-2 text-amber-800">Unsaved changes</span>}
          </p>}
          {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          {setup.drafts.length > 0 && <label className="text-sm font-semibold">Saved timetables
            <select className={field} disabled={busy || hasChanges} value={opened?.id ?? ""} onChange={event => router.push(dashboardUrl(periodId, Number(event.target.value)))}>
              <option value="" disabled>Open a saved timetable</option>
              {setup.drafts.map(draft => <option key={draft.id} value={draft.id}>
                Version {draft.version}{draft.status === "PUBLISHED" ? " (published)" : ""}
              </option>)}
            </select>
          </label>}
          {preview && !editing && <button type="button" className={secondary} disabled={busy} onClick={() => { setExporting(false); setEditing(true); }}>Edit</button>}
          {saved && opened && !editing && <button type="button" className={secondary} disabled={busy} aria-expanded={exporting} onClick={() => setExporting(!exporting)}>Export PDF</button>}
          {preview && editing && <>
            <button type="button" className={secondary} disabled={busy} onClick={cancelEdit}>Cancel</button>
            <button type="button" className={button} disabled={busy || !hasChanges || !preview.review.valid} onClick={saveChanges}>Save all changes</button>
          </>}
          {preview && !editing && status === "DRAFT" && <button type="button" className={button} disabled={busy} onClick={publish}>Publish timetable</button>}
        </div>
      </div>
      {!preview && !errors.length && <p className="text-sm text-slate-600">There is no saved timetable for this period yet. Generate one from Timetable Setup.</p>}
      {busy && <p role="status" className="text-sm text-slate-600">Working...</p>}
      {preview && <TimetableIssues title="Could not complete this" messages={errors} issues={issues} exams={preview.review.exams} />}
    </section>}
    {/* Always the saved version, never unsaved edits. */}
    {setup && saved && opened && <ExamTimetableExport
      open={exporting}
      exams={saved.review.exams}
      semesterNames={setup.exams.filter(exam => exam.enabled).map(exam => exam.semester)}
      startDate={period.start}
      onClose={() => setExporting(false)}
    />}
    {setup && preview && <div className="space-y-6 print:hidden"><ExamTimetableEditor
      key={`${opened?.id ?? "new"}:${editing}`}
      periodId={periodId}
      slots={setup.slots}
      preview={preview}
      editable={editing}
      disabled={busy}
      onPreviewChange={edited}
    /></div>}
  </>;
}
