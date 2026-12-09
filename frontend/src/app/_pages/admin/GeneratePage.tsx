
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CalendarRange, Loader2 } from "lucide-react";

import { api, errorMessages } from "@/features/timetable/api";

import {
  examApi,
  isSolverEngine,
  rejectedGeneration,
  storePreview,
} from "@/features/timetable/examApi";

import type {
  AcademicYear,
  Engine,
  GeneratedDraft,
  Module,
  Semester,
  ExamModuleRow,
} from "@/features/timetable/types";

import ExamModuleForm from "@/features/timetable/components/ExamModuleForm";

import {
  formatSemesterName,
} from "@/features/timetable/utils/formatSemesterName";

import {
  DEFAULT_EXAM_DURATION,
  isValidExamDuration,
} from "@/features/timetable/utils/examDuration";

type Row = ExamModuleRow;

const input =
  "mt-2 w-full rounded-xl border border-[#d9c59f] bg-white px-3 py-2.5 text-sm";

const button =
  "rounded-xl bg-[#4b2a0a] px-5 py-3 text-sm font-semibold text-white hover:bg-[#633a12] disabled:opacity-50 disabled:cursor-not-allowed";

const eventType = "EXAM";

export default function GeneratePage() {
  const router = useRouter();

  // Academic year and semester state

  const [semesters, setSemesters] =
    useState<Semester[]>([]);

  const [semesterIds, setSemesterIds] =
    useState<number[]>([]);

  const [academicYear, setAcademicYear] =
    useState("");

  const [academicYears, setAcademicYears] =
    useState<string[]>([]);

  const [loadingYears, setLoadingYears] =
    useState(true);

  const [yearsError, setYearsError] =
    useState("");

  // Calendar period state

  const [startingDate, setStartingDate] =
    useState("");

  const [endingDate, setEndingDate] =
    useState("");

  const [holiday, setHoliday] =
    useState("");

  const [holidayDates, setHolidayDates] =
    useState<string[]>([]);

  // Exam requirements state

  const [modules, setModules] =
    useState<Row[]>([]);

  // Shared paper groups (module ids). Sent with the requirements;
  // the backend does not store them yet.
  const [sharedGroups, setSharedGroups] =
    useState<number[][]>([]);

  const [stage, setStage] =
    useState<"setup" | "review">("setup");

  const [periodId, setPeriodId] =
    useState<number | null>(null);

  // The academic period choice the loaded modules belong to. Going back to step 1 and on to step 2
  // with the same choice keeps the module settings; a changed choice loads the modules again.
  const [loadedSelection, setLoadedSelection] =
    useState<string | null>(null);

  const selectionKey = JSON.stringify([
    academicYear.trim(),
    startingDate,
    endingDate,
    [...semesterIds].sort((a, b) => a - b),
  ]);

  // Generation state

  const [busy, setBusy] =
    useState(false);

  const [busyMessage, setBusyMessage] =
    useState("");

  const [engine, setEngine] =
    useState<Engine>("gurobi");

  // Last solver run (explanation, problems and the saved draft id)

  const [generation, setGeneration] =
    useState<GeneratedDraft | null>(null);

  const [requirementsSaved, setRequirementsSaved] =
    useState(false);

  const [previewReady, setPreviewReady] =
    useState(false);

  const [loading, setLoading] =
    useState(false);

  const [errors, setErrors] =
    useState<string[]>([]);

  const setError = (message: string) =>
    setErrors(message ? [message] : []);

  const inFlight = useRef(false);

  const semesterRequest = useRef(0);

  // Load semesters from backend

  async function loadSemesters(year: string) {
    const requestId = ++semesterRequest.current;

    setSemesters([]);
    setSemesterIds([]);
    setModules([]);

    setLoading(Boolean(year));
    setError("");

    if (!year) return;

    try {
      const query = new URLSearchParams({
        academicYear: year,
      });

      const rows = await api<Semester[]>(
        `semesters?${query}`
      );

      if (requestId === semesterRequest.current) {
        setSemesters(rows);
      }
    } catch (error) {
      if (requestId === semesterRequest.current) {
        setError(
          error instanceof Error
            ? error.message
            : "Unable to load semesters."
        );
      }
    } finally {
      if (requestId === semesterRequest.current) {
        setLoading(false);
      }
    }
  }

  function changeAcademicYear(year: string) {
    setAcademicYear(year);
    void loadSemesters(year);
  }

  // Load academic years

  function loadAcademicYears(
    isCurrent: () => boolean = () => true
  ) {
    return api<AcademicYear[]>("academic-years")
      .then(data => {
        if (!isCurrent()) return;

        const years = [
          ...new Set(
            data
              .map(item => item.academicYear)
              .filter(
                year =>
                  typeof year === "string" &&
                  year.trim()
              )
          ),
        ];

        setAcademicYears(years);

        setAcademicYear(current =>
          years.includes(current)
            ? current
            : ""
        );
      })
      .catch((error: unknown) => {
        if (!isCurrent()) return;

        setAcademicYears([]);
        setAcademicYear("");

        setYearsError(
          error instanceof Error
            ? error.message
            : "Unable to load academic years."
        );
      })
      .finally(() => {
        if (isCurrent()) {
          setLoadingYears(false);
        }
      });
  }

  useEffect(() => {
    let active = true;

    void loadAcademicYears(() => active);

    return () => {
      active = false;
    };
  }, []);

  // Review selected modules

  async function review(event: React.FormEvent) {
    event.preventDefault();

    if (inFlight.current) return;

    if (
      loading ||
      !semesterIds.length ||
      semesterIds.some(
        id =>
          !semesters.some(
            semester =>
              semester.semesterId === id
          )
      ) ||
      !academicYears.includes(academicYear) ||
      !startingDate ||
      !endingDate ||
      endingDate < startingDate
    ) {
      setError(
        "Select an academic year, a valid date range, and at least one semester."
      );

      return;
    }

    if (loadedSelection === selectionKey) {
      setError("");
      setStage("review");
      return;
    }

    inFlight.current = true;
    setBusy(true);
    setError("");

    try {
      const rows = await api<Module[]>(
        "modules",
        {
          semesterIds,
        }
      );

      setModules(
        rows.map(module => ({
          ...module,
          hasExam: false,
          examDurationMinutes: null,
          examGapDays: null,
          requiredVenueType: null,
        }))
      );

      setSharedGroups([]);

      setLoadedSelection(selectionKey);

      setStage("review");

    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Unable to load modules."
      );
    } finally {
      setBusy(false);
      inFlight.current = false;
    }
  }

  // Validate and generate timetable

  async function save() {
    if (inFlight.current) return;

    const selectedExams = modules.filter(
      module => module.hasExam
    );

    if (!selectedExams.length) {
      setError(
        "Select at least one module that has an exam."
      );

      return;
    }

    // Validate exam durations

    const durationErrors = selectedExams
      .filter(
        module =>
          !isValidExamDuration(
            module.examDurationMinutes
          )
      )
      .map(
        module =>
          `${module.moduleCode} ${module.moduleName}: enter a duration between 30 minutes and 4 hours 30 minutes.`
      );

    // Validate exam gap days

    const gapErrors = selectedExams
      .filter(module => {
        const gap = module.examGapDays;

        return (
          gap != null &&
          (
            !Number.isSafeInteger(gap) ||
            gap < 0 ||
            gap > 2147483647
          )
        );
      })
      .map(
        module =>
          `${module.moduleCode}: enter a valid non-negative whole number for exam gap days.`
      );

    // Validate shared paper groups

    const sharedErrors = sharedGroups
      .filter(group => {
        const members = modules.filter(module =>
          group.includes(module.moduleId)
        );

        return (
          members.length < 2 ||
          members.some(module => !module.hasExam) ||
          new Set(
            members.map(
              module => module.requiredVenueType ?? null
            )
          ).size > 1
        );
      })
      .map(group =>
        `Shared paper group ${sharedGroups.indexOf(group) + 1}: all modules need an exam and the same required venue type.`
      );

    const validationErrors = [
      ...durationErrors,
      ...gapErrors,
      ...sharedErrors,
    ];

    if (validationErrors.length > 0) {
      setErrors(validationErrors);
      return;
    }

    inFlight.current = true;

    setBusy(true);
    setError("");
    setGeneration(null);

    try {
      // Step 1: Create calendar period

      setBusyMessage(
        "Saving the calendar period..."
      );

      let id = periodId;

      if (id === null) {
        const result = await api<{
          periodId: number;
          eventType: string;
        }>("setup", {
          startingDate,
          endingDate,
          academicYear: academicYear.trim(),
          eventType,
          semesterIds,

          holidayDates: holidayDates.filter(
            date =>
              date >= startingDate &&
              date <= endingDate
          ),
        });

        id = result.periodId;

        setPeriodId(id);
      }

      // Step 2: Save exam requirements

      if (!requirementsSaved) {
        setBusyMessage(
          "Saving exam requirements..."
        );

        try {
          await api<void>("requirements", {
            periodIds: [id],

            modules: modules.map(module => ({
              moduleId: module.moduleId,

              hasExam: module.hasExam,

              examDurationMinutes:
                module.hasExam
                  ? module.examDurationMinutes
                  : null,

              examGapDays:
                module.hasExam
                  ? module.examGapDays ?? null
                  : null,

              requiredVenueType:
                module.hasExam
                  ? module.requiredVenueType ?? null
                  : null,
            })),

            sharedExamPairs: sharedGroups.map(group => ({
              moduleIds: group,
            })),
          });

        } catch (error) {
          // The backend may complete a request
          // even after a browser timeout.

          const existing = await examApi
            .setup(id)
            .catch(() => null);

          const active = existing?.exams.filter(
            exam => exam.enabled
          );

          // Existing setup response does not expose
          // gap days or required venue type.
          // Do not assume those fields were saved.

          const hasCustomRequirements =
            sharedGroups.length > 0 ||
            selectedExams.some(
              module =>
                module.examGapDays != null ||
                module.requiredVenueType != null
            );

          if (
            hasCustomRequirements ||
            !active ||
            active.length !== selectedExams.length ||
            !selectedExams.every(module =>
              active.some(
                exam =>
                  exam.moduleId === module.moduleId &&
                  exam.durationMinutes ===
                    module.examDurationMinutes
              )
            )
          ) {
            throw error;
          }
        }

        setRequirementsSaved(true);
      }

      const dashboard =
        `/admin/exam-timetable?periodId=${id}`;

      // Step 3 (solver): DB -> ai-service -> saved draft

      if (isSolverEngine(engine)) {
        setBusyMessage(
          "The solver is building the timetable. This can take a few minutes."
        );

        try {
          const result = await examApi.generate(
            id,
            engine
          );

          setGeneration(result);

          if (result.timetableId !== null) {
            router.push(
              `${dashboard}&draftId=${result.timetableId}`
            );
          }
        } catch (error) {
          const rejected = rejectedGeneration(error);

          if (!rejected) throw error;

          setGeneration(rejected);
          setErrors(
            rejected.problems.length
              ? rejected.problems
              : ["The solver did not save a timetable."]
          );
        }

        return;
      }

      // Step 3: Generate timetable preview

      setBusyMessage(
        engine === "gemini"
          ? "Gemini is generating the timetable. This can take several minutes."
          : "Generating the timetable..."
      );

      const preview = await examApi.preview(
        id,
        engine
      );

      storePreview(id, preview);

      setPreviewReady(true);

      // Step 4: Save a valid draft

      if (
        preview.review.valid &&
        preview.review.studentMembershipsComplete
      ) {
        setBusyMessage(
          "Saving the draft timetable..."
        );

        const saved = await examApi.save(
          id,
          preview.assignments,
          false
        );

        storePreview(id, null);

        router.push(
          `${dashboard}&draftId=${saved.timetableId}`
        );

      } else {
        // Open preview for manual review

        router.push(dashboard);
      }

    } catch (error) {
      setErrors(errorMessages(error));

    } finally {
      setBusy(false);
      inFlight.current = false;
    }
  }

  const selectedNames = semesters
    .filter(semester =>
      semesterIds.includes(
        semester.semesterId
      )
    )
    .map(semester =>
      formatSemesterName(
        semester.semesterName
      )
    )
    .join(", ");

  const selectedCount = modules.filter(
    module => module.hasExam
  ).length;

  // Step 2 can be opened from the step bar once its modules are loaded for this academic period.
  const canOpenRequirements =
    loadedSelection !== null &&
    (periodId !== null || loadedSelection === selectionKey);

  function goToStep(step: "setup" | "review") {
    if (busy || step === stage) return;
    if (step === "review" && !canOpenRequirements) return;
    setError("");
    setStage(step);
  }

  return (
    <div
      className={`mx-auto space-y-6 py-8 ${
        // The module table needs the full width; the setup form stays narrow.
        stage === "review"
          ? "max-w-[1700px] px-3 sm:px-4"
          : "max-w-6xl px-4 sm:px-8"
      }`}
    >

      {/* Page heading */}

      <div className="border-b border-[#ebdcb9] pb-5">

        <p className="text-xs font-bold uppercase tracking-widest text-[#916528]">
          Academic planning
        </p>

        <h1 className="mt-2 text-3xl font-bold text-[#4b2a0a]">
          Exam timetable setup
        </h1>

        <p className="mt-2 text-sm text-[#7a4a1d]">
          Choose an academic period, configure exam
          requirements, and generate a draft timetable.
        </p>

      </div>

      {/* Setup progress */}

      <ol
        className="flex flex-wrap gap-3 text-sm text-[#4b2a0a]"
        aria-label="Setup progress"
      >

        {[
          {
            value: "setup",
            label: "Academic period",
          },
          {
            value: "review",
            label: "Exam requirements",
          },
        ].map((step, index) => {
          const current = stage === step.value;
          const blocked =
            busy ||
            (step.value === "review" && !canOpenRequirements);

          return (
            <li key={step.value}>
              <button
                type="button"
                aria-current={current ? "step" : undefined}
                disabled={!current && blocked}
                title={
                  step.value === "review" && !canOpenRequirements
                    ? "Choose the academic period and select Review modules first."
                    : undefined
                }
                onClick={() =>
                  goToStep(step.value as "setup" | "review")
                }
                className={`rounded-full border px-4 py-2 ${
                  current
                    ? "bg-[#f5c04a] border-[#f5c04a] font-bold"
                    : "border-[#ebdcb9] hover:bg-[#fbf7ee] disabled:cursor-not-allowed disabled:opacity-50"
                }`}
              >
                {index + 1}. {step.label}
              </button>
            </li>
          );
        })}

      </ol>

      {/* Error messages */}

      {errors.length > 0 && (
        <section
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >

          <h2 className="font-bold">
            What needs attention
          </h2>

          <ul className="mt-2 list-disc space-y-1 pl-5">

            {errors.map((message, index) => (
              <li key={`${index}-${message}`}>
                {message}
              </li>
            ))}

          </ul>

        </section>
      )}

      {/* Academic period setup */}

      {stage === "setup" && (
        <form
          onSubmit={review}
          className="space-y-6 rounded-2xl border border-[#ebdcb9] bg-white p-5 sm:p-8"
        >

          <h2 className="flex items-center gap-2 text-lg font-bold text-[#4b2a0a]">

            <CalendarRange size={22} />

            Academic period

          </h2>

          {periodId !== null && (
            <p className="rounded-lg bg-[#fbf7ee] p-3 text-sm text-[#4b2a0a]">
              Calendar period #{periodId} is saved, so its dates and semesters can no longer change.
              Use step 2 to continue with its exam requirements.
            </p>
          )}

          <fieldset
            disabled={busy || periodId !== null}
            className="grid gap-5 sm:grid-cols-2"
          >

            {/* Academic year */}

            <div>

              <label
                htmlFor="academicYear"
                className="text-sm font-semibold"
              >
                Academic year
              </label>

              <select
                id="academicYear"
                className={input}
                required
                value={academicYear}
                disabled={
                  loadingYears ||
                  !academicYears.length
                }
                aria-describedby={
                  yearsError ||
                  (
                    !loadingYears &&
                    !academicYears.length
                  )
                    ? "academicYearStatus"
                    : undefined
                }
                onChange={event =>
                  changeAcademicYear(
                    event.target.value
                  )
                }
              >

                <option value="" disabled>

                  {loadingYears
                    ? "Loading academic years..."
                    : "Select academic year"}

                </option>

                {academicYears.map(year => (
                  <option
                    key={year}
                    value={year}
                  >
                    {year}
                  </option>
                ))}

              </select>

              {!loadingYears &&
                (
                  yearsError ||
                  !academicYears.length
                ) && (
                  <div
                    id="academicYearStatus"
                    className="mt-2 text-xs"
                  >

                    <p
                      role={
                        yearsError
                          ? "alert"
                          : "status"
                      }
                      className={
                        yearsError
                          ? "text-rose-700"
                          : "text-slate-500"
                      }
                    >

                      {yearsError
                        ? `Unable to load academic years. ${yearsError}`
                        : "No academic years available."}

                    </p>

                    <button
                      type="button"
                      className="mt-2 underline"
                      onClick={() => {
                        setLoadingYears(true);
                        setYearsError("");
                        void loadAcademicYears();
                      }}
                    >
                      Reload academic years
                    </button>

                  </div>
                )}

            </div>

            {/* Fixed examination period type */}

            <div>

              <p className="text-sm font-semibold">
                Period type
              </p>

              <div className={`${input} bg-[#fbf7ee] text-[#4b2a0a]`}>
                Examinations
              </div>

            </div>

            {/* Starting date */}

            <label className="text-sm font-semibold">

              Start date

              <input
                className={input}
                type="date"
                required
                value={startingDate}
                onChange={event =>
                  setStartingDate(
                    event.target.value
                  )
                }
              />

            </label>

            {/* Ending date */}

            <label className="text-sm font-semibold">

              End date

              <input
                className={input}
                type="date"
                required
                min={startingDate}
                value={endingDate}
                onChange={event =>
                  setEndingDate(
                    event.target.value
                  )
                }
              />

            </label>

          </fieldset>

          {/* Holiday management */}

          <fieldset
            disabled={busy}
            className="space-y-2"
          >

            <legend className="text-sm font-semibold">
              Additional holidays (optional)
            </legend>

            <div className="flex flex-wrap items-end gap-2">

              <label className="text-xs text-slate-600">

                Holiday date

                <input
                  aria-label="Holiday date"
                  className={input}
                  type="date"
                  min={startingDate}
                  max={endingDate}
                  value={holiday}
                  onChange={event =>
                    setHoliday(
                      event.target.value
                    )
                  }
                />

              </label>

              <button
                type="button"
                className="rounded-xl border border-[#d9c59f] px-4 py-2.5 text-sm disabled:opacity-50"
                disabled={
                  !startingDate ||
                  !endingDate ||
                  !holiday ||
                  holiday < startingDate ||
                  holiday > endingDate ||
                  holidayDates.includes(holiday)
                }
                onClick={() => {
                  setHolidayDates(dates =>
                    [...dates, holiday].sort()
                  );

                  setHoliday("");
                }}
              >

                Exclude date

              </button>

            </div>

            {holidayDates.length > 0 && (
              <ul className="flex flex-wrap gap-2">

                {holidayDates.map(date => (
                  <li key={date}>

                    <button
                      type="button"
                      className="rounded-full border border-[#d9c59f] px-3 py-1 text-sm"
                      aria-label={`Remove holiday ${date}`}
                      onClick={() =>
                        setHolidayDates(dates =>
                          dates.filter(
                            item => item !== date
                          )
                        )
                      }
                    >
                      {date} ×
                    </button>

                  </li>
                ))}

              </ul>
            )}

          </fieldset>

          {/* Semester selection */}

          <fieldset disabled={busy || loading || periodId !== null}>

            <legend className="mb-3 text-sm font-bold">

              Semesters{" "}

              <span className="font-normal text-slate-500">
                ({semesterIds.length} selected)
              </span>

            </legend>

            {!academicYear ? (

              <p className="text-sm text-slate-500">
                Select an academic year to view its semesters.
              </p>

            ) : loading ? (

              <p
                role="status"
                className="text-sm"
              >
                Loading semesters for {academicYear}...
              </p>

            ) : semesters.length ? (

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">

                {semesters.map(semester => (
                  <label
                    key={semester.semesterId}
                    className={`flex cursor-pointer items-center gap-3 rounded-xl border p-4 text-sm ${
                      semesterIds.includes(
                        semester.semesterId
                      )
                        ? "border-[#4b2a0a] bg-[#fbf7ee]"
                        : "border-[#ebdcb9]"
                    }`}
                  >

                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[#4b2a0a]"
                      checked={semesterIds.includes(
                        semester.semesterId
                      )}
                      onChange={event =>
                        setSemesterIds(ids =>
                          event.target.checked
                            ? [
                                ...ids,
                                semester.semesterId,
                              ]
                            : ids.filter(
                                id =>
                                  id !== semester.semesterId
                              )
                        )
                      }
                    />

                    {formatSemesterName(
                      semester.semesterName
                    )}

                  </label>
                ))}

              </div>

            ) : (

              <p className="text-sm text-slate-500">
                No semesters available for {academicYear}.
                Reload to try again.
              </p>

            )}

          </fieldset>

          {/* Review modules button */}

          <div className="flex flex-wrap items-center gap-4">

            <button
              type="submit"
              className={button}
              disabled={
                busy ||
                loading ||
                loadingYears ||
                !semesters.length ||
                !academicYears.length
              }
            >

              {busy
                ? "Loading modules..."
                : "Review modules"}

            </button>

            <button
              type="button"
              className="text-sm underline"
              disabled={
                busy ||
                loading ||
                !academicYear
              }
              onClick={() =>
                void loadSemesters(academicYear)
              }
            >
              Reload semesters
            </button>

          </div>

        </form>
      )}

      {/* Exam requirements review */}

      {stage === "review" && (
        <section className="space-y-5 rounded-2xl border border-[#ebdcb9] bg-white p-3 sm:p-5">

          <div className="flex flex-wrap justify-between gap-4">

            <div>

              <h2 className="text-xl font-bold text-[#4b2a0a]">
                Exam requirements
              </h2>

              <p className="mt-1 text-sm text-slate-600">
                {academicYear} · {startingDate} to {endingDate}
              </p>

              <p className="mt-1 text-sm text-slate-500">
                Semesters: {selectedNames}
              </p>

            </div>

            {periodId === null && (
              <button
                type="button"
                className="text-sm underline"
                disabled={busy}
                onClick={() => {
                  setStage("setup");
                  setError("");
                }}
              >
                Change selection
              </button>
            )}

          </div>

          {/* Saved period status */}

          {periodId !== null && (
            <p className="rounded-lg bg-[#fbf7ee] p-3 text-sm">

              Calendar period #{periodId} saved.

              {requirementsSaved &&
                " Exam requirements saved. You can retry generation for this same period."}

            </p>
          )}

          <p className="text-sm text-slate-600">

            Select modules that have an exam.
            Configure exam duration, optional gap days,
            and required venue type.

          </p>

          <p className="text-sm font-semibold text-[#4b2a0a]">
            {selectedCount} of {modules.length} modules selected.
          </p>

          {/* Reusable exam module form */}

          <ExamModuleForm
            semesters={semesters.filter(
              semester =>
                semesterIds.includes(
                  semester.semesterId
                )
            )}
            modules={modules}
            disabled={busy || requirementsSaved}
            onSelectAll={selected => {
              // A selected module gets the default 3 h unless it already has a duration;
              // an unselected module has no duration.
              setModules(rows =>
                rows.map(row => ({
                  ...row,
                  hasExam: selected,
                  examDurationMinutes: selected
                    ? row.examDurationMinutes ?? DEFAULT_EXAM_DURATION
                    : null,
                }))
              );

              // A module without an exam cannot share a paper.
              if (!selected) {
                setSharedGroups([]);
              }
            }}
            sharedGroups={sharedGroups}
            onSharedGroupsChange={setSharedGroups}
            onChange={(moduleId, patch) => {
              // A module without an exam leaves its shared paper group;
              // a group left with fewer than two modules is removed.
              if (patch.hasExam === false) {
                setSharedGroups(groups =>
                  groups
                    .map(group =>
                      group.filter(id => id !== moduleId)
                    )
                    .filter(group => group.length >= 2)
                );
              }

              setModules(rows =>
                rows.map(row => {
                  if (row.moduleId !== moduleId) return row;
                  const next = { ...row, ...patch };
                  // Ticking "Has exam" fills the default 3 h; unticking empties the duration.
                  if (patch.hasExam === true && next.examDurationMinutes == null) {
                    next.examDurationMinutes = DEFAULT_EXAM_DURATION;
                  }
                  if (patch.hasExam === false) {
                    next.examDurationMinutes = null;
                  }
                  return next;
                })
              );
            }}
          />

          {!modules.length && (
            <p className="text-sm text-slate-600">
              No modules match these semesters.
              Change the selection or add module records
              before saving exam requirements.
            </p>
          )}

          {/* Scheduler selection */}

          <label className="block max-w-xs text-sm font-semibold">

            Generate with

            <select
              className={input}
              value={engine}
              disabled={busy}
              onChange={event =>
                setEngine(
                  event.target.value as Engine
                )
              }
            >

              <option value="gurobi">
                Gurobi solver
              </option>

              <option value="cp-sat">
                CP-SAT solver
              </option>

              <option value="gemini">
                Gemini
              </option>

              <option value="java">
                Java scheduler
              </option>

            </select>

          </label>

          {/* Generate timetable */}

          <div className="flex flex-wrap items-center gap-4">

            <button
              type="button"
              className={button}
              disabled={
                busy ||
                !modules.some(
                  module => module.hasExam
                )
              }
              onClick={() => void save()}
            >

              {busy ? (

                <span
                  role="status"
                  className="flex items-center gap-2"
                >

                  <Loader2
                    size={16}
                    className="animate-spin"
                  />

                  {busyMessage}

                </span>

              ) : (

                "Generate timetable"

              )}

            </button>

            {generation?.timetableId != null && (
              <Link
                className="text-sm underline"
                href={`/admin/exam-timetable?periodId=${periodId}&draftId=${generation.timetableId}`}
              >
                Open draft version {generation.version}
              </Link>
            )}

            {previewReady && (
              <Link
                className="text-sm underline"
                href={`/admin/exam-timetable?periodId=${periodId}`}
              >
                Open generated preview
              </Link>
            )}

          </div>

          {generation && (generation.explanation || generation.solverStatus) && (
            <div className="rounded-xl border border-[#d9c59f] bg-[#fffaf0] p-4 text-sm">
              <p className="font-semibold">
                {generation.solver ?? "Solver"} result: {generation.solverStatus ?? "unknown"}
              </p>
              {generation.explanation && (
                <p className="mt-2 whitespace-pre-line">
                  {generation.explanation}
                </p>
              )}
            </div>
          )}

        </section>
      )}

    </div>
  );
}
