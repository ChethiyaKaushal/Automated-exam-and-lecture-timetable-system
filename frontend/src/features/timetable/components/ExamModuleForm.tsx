
"use client";

import type {
  ExamModuleRow,
  ExamVenueType,
  Semester,
} from "@/features/timetable/types";

import {
  formatSemesterName,
} from "@/features/timetable/utils/formatSemesterName";

import {
  HOUR_OPTIONS,
  MINUTE_OPTIONS,
  splitDuration,
  toTotalMinutes,
  isValidExamDuration,
  formatExamDuration,
} from "@/features/timetable/utils/examDuration";

type Props = {
  semesters: Semester[];
  modules: ExamModuleRow[];
  disabled: boolean;
  onSelectAll: (selected: boolean) => void;
  onChange: (
    moduleId: number,
    patch: Partial<
      Pick<
        ExamModuleRow,
        | "hasExam"
        | "examDurationMinutes"
        | "examGapDays"
        | "requiredVenueType"
      >
    >
  ) => void;
};

const VENUE_TYPES: {
  value: ExamVenueType;
  label: string;
}[] = [
  {
    value: "LECTURE_HALL",
    label: "Lecture Hall",
  },
  {
    value: "COMPUTER_CENTER",
    label: "Computer Center",
  },
  {
    value: "AUDITORIUM",
    label: "Auditorium",
  },
  {
    value: "LECTURE_THEATRE",
    label: "Lecture Theatre",
  },
  {
    value: "DRAWING_OFFICE",
    label: "Drawing Office",
  },
];

const inputClass =
  "mt-1 w-full rounded-lg border border-[#d9c59f] bg-white p-2 text-sm disabled:bg-slate-100";

const getDepartmentName = (module: ExamModuleRow) =>
  module.departmentName?.trim() || "Unnamed department";

export default function ExamModuleForm({
  semesters,
  modules,
  disabled,
  onChange,
  onSelectAll,
}: Props) {
  const selectedCount = modules.filter(
    module => module.hasExam
  ).length;

  const allSelected =
    modules.length > 0 &&
    selectedCount === modules.length;

  return (
    <div className="space-y-6">

      {/* Select all modules */}

      <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-[#d9c59f] bg-[#fbf7ee] px-4 py-3 text-sm font-semibold text-[#4b2a0a]">

        <input
          type="checkbox"
          checked={allSelected}
          ref={node => {
            if (node) {
              node.indeterminate =
                selectedCount > 0 && !allSelected;
            }
          }}
          disabled={disabled || !modules.length}
          onChange={event =>
            onSelectAll(event.target.checked)
          }
          className="h-4 w-4 accent-[#4b2a0a]"
        />

        Select all modules

        <span className="ml-auto text-xs font-normal text-[#7a4a1d]">
          {selectedCount} / {modules.length} selected
        </span>

      </label>

      {/* Semester grouping */}

      {semesters.map(semester => {
        const semesterModules = modules.filter(
          module =>
            module.semesterId === semester.semesterId
        );

        const departmentNames = [
          ...new Set(
            semesterModules.map(getDepartmentName)
          ),
        ].sort((a, b) => a.localeCompare(b));

        const heading = formatSemesterName(
          semesterModules
            .find(module => module.semesterName?.trim())
            ?.semesterName.trim() ||
          semester.semesterName?.trim() ||
          `Semester ${semester.semesterId}`
        );

        return (
          <section
            key={semester.semesterId}
            aria-labelledby={`semester-${semester.semesterId}-heading`}
            className="overflow-hidden rounded-2xl border border-[#d9c59f]"
          >

            <header className="flex flex-wrap items-center justify-between gap-3 bg-[#4b2a0a] px-4 py-4 text-white sm:px-5">

              <div>
                <p className="text-[10px] font-bold uppercase tracking-widest text-[#f5c04a]">
                  Semester
                </p>

                <h3
                  id={`semester-${semester.semesterId}-heading`}
                  className="mt-1 text-lg font-bold"
                >
                  {heading}
                </h3>
              </div>

              <span className="rounded-full bg-white/10 px-3 py-1 text-xs text-amber-100">
                {
                  semesterModules.filter(
                    module => module.hasExam
                  ).length
                }
                {" / "}
                {semesterModules.length} exams selected
              </span>

            </header>

            <div className="space-y-5 bg-[#fcf9f2] p-3 sm:p-5">

              {!semesterModules.length && (
                <p className="py-3 text-sm text-slate-500">
                  No modules available for this semester.
                </p>
              )}

              {/* Department grouping */}

              {departmentNames.map(departmentName => {
                const departmentModules = semesterModules
                  .filter(
                    module =>
                      getDepartmentName(module) ===
                      departmentName
                  )
                  .sort(
                    (a, b) =>
                      a.moduleCode.localeCompare(
                        b.moduleCode,
                        undefined,
                        { numeric: true }
                      ) ||
                      (a.curriculum || "").localeCompare(
                        b.curriculum || ""
                      ) ||
                      a.moduleId - b.moduleId
                  );

                const headingId =
                  `semester-${semester.semesterId}-department-${encodeURIComponent(departmentName)}-heading`;

                return (
                  <section
                    key={departmentName}
                    aria-labelledby={headingId}
                    className="overflow-hidden rounded-xl border border-[#ebdcb9] bg-white"
                  >

                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ebdcb9] bg-[#f4e7c8] px-4 py-3">

                      <div>
                        <p className="text-[10px] font-semibold uppercase tracking-wider text-[#7a4a1d]">
                          Department
                        </p>

                        <h4
                          id={headingId}
                          className="mt-0.5 text-sm font-bold text-[#4b2a0a]"
                        >
                          {departmentName}
                        </h4>
                      </div>

                      <span className="text-xs text-[#7a4a1d]">
                        {departmentModules.length}
                        {" "}
                        {departmentModules.length === 1
                          ? "module"
                          : "modules"}
                      </span>

                    </div>

                    <div className="overflow-x-auto">

                      <table
                        aria-labelledby={headingId}
                        className="w-full min-w-[1150px] table-fixed text-left text-sm"
                      >

                        <colgroup>
                          <col className="w-28" />
                          <col />
                          <col className="w-24" />
                          <col className="w-20" />
                          <col className="w-60" />
                          <col className="w-36" />
                          <col className="w-52" />
                        </colgroup>

                        <thead className="border-b border-[#ebdcb9] bg-[#fbf7ee] text-xs text-[#7a4a1d]">

                          <tr>
                            <th scope="col" className="px-4 py-3">
                              Module code
                            </th>

                            <th scope="col" className="px-4 py-3">
                              Module name
                            </th>

                            <th scope="col" className="px-4 py-3">
                              Curriculum
                            </th>

                            <th scope="col" className="px-4 py-3 text-center">
                              Has exam
                            </th>

                            <th scope="col" className="px-4 py-3 text-center">
                              Exam duration
                            </th>

                            <th scope="col" className="px-4 py-3">
                              Exam gap days
                            </th>

                            <th scope="col" className="px-4 py-3">
                              Required venue type
                            </th>
                          </tr>

                        </thead>

                        <tbody className="divide-y divide-[#ebdcb9]">

                          {departmentModules.map(module => {
                            const label =
                              `${module.moduleCode}, ${module.moduleName}, ${heading}`;

                            const duration =
                              module.examDurationMinutes ?? 0;

                            const { hours, minutes } =
                              splitDuration(duration);

                            const validDuration =
                              isValidExamDuration(duration);

                            const fieldsDisabled =
                              disabled || !module.hasExam;

                            const durationErrorId =
                              `duration-error-${module.moduleId}`;

                            const gapErrorId =
                              `gap-error-${module.moduleId}`;

                            const gapDays =
                              module.examGapDays;

                            const validGap =
                              gapDays == null ||
                              (
                                Number.isSafeInteger(gapDays) &&
                                gapDays >= 0 &&
                                gapDays <= 2147483647
                              );

                            return (
                              <tr
                                key={module.moduleId}
                                className={
                                  module.hasExam
                                    ? "bg-amber-50/40"
                                    : ""
                                }
                              >

                                <th
                                  scope="row"
                                  className="px-4 py-3 align-middle font-semibold text-[#4b2a0a] [overflow-wrap:anywhere]"
                                >
                                  {module.moduleCode}
                                </th>

                                <td className="px-4 py-3 align-middle [overflow-wrap:anywhere]">
                                  {module.moduleName}
                                </td>

                                <td className="px-4 py-3 align-middle text-xs text-slate-500 [overflow-wrap:anywhere]">
                                  {module.curriculum || "-"}
                                </td>

                                {/* Has exam */}

                                <td className="px-4 py-3 text-center align-middle">

                                  <input
                                    aria-label={`Has exam for ${label}`}
                                    type="checkbox"
                                    disabled={disabled}
                                    checked={module.hasExam}
                                    className="h-4 w-4 accent-[#4b2a0a]"
                                    onChange={event =>
                                      onChange(
                                        module.moduleId,
                                        {
                                          hasExam:
                                            event.target.checked,
                                        }
                                      )
                                    }
                                  />

                                </td>

                                {/* Hours and minutes */}

                                <td className="px-4 py-3 align-middle">

                                  <div className="grid grid-cols-2 gap-2">

                                    <label className="text-xs font-semibold text-[#7a4a1d]">

                                      Hours

                                      <select
                                        aria-label={`Exam hours for ${label}`}
                                        aria-invalid={
                                          module.hasExam &&
                                          !validDuration
                                        }
                                        aria-describedby={
                                          module.hasExam &&
                                          !validDuration
                                            ? durationErrorId
                                            : undefined
                                        }
                                        disabled={fieldsDisabled}
                                        value={hours}
                                        onChange={event =>
                                          onChange(
                                            module.moduleId,
                                            {
                                              examDurationMinutes:
                                                toTotalMinutes(
                                                  Number(
                                                    event.target.value
                                                  ),
                                                  minutes
                                                ),
                                            }
                                          )
                                        }
                                        className={inputClass}
                                      >

                                        {HOUR_OPTIONS.map(hour => (
                                          <option
                                            key={hour}
                                            value={hour}
                                          >
                                            {hour} h
                                          </option>
                                        ))}

                                      </select>

                                    </label>

                                    <label className="text-xs font-semibold text-[#7a4a1d]">

                                      Minutes

                                      <select
                                        aria-label={`Exam minutes for ${label}`}
                                        aria-invalid={
                                          module.hasExam &&
                                          !validDuration
                                        }
                                        aria-describedby={
                                          module.hasExam &&
                                          !validDuration
                                            ? durationErrorId
                                            : undefined
                                        }
                                        disabled={fieldsDisabled}
                                        value={minutes}
                                        onChange={event =>
                                          onChange(
                                            module.moduleId,
                                            {
                                              examDurationMinutes:
                                                toTotalMinutes(
                                                  hours,
                                                  Number(
                                                    event.target.value
                                                  )
                                                ),
                                            }
                                          )
                                        }
                                        className={inputClass}
                                      >

                                        {MINUTE_OPTIONS.map(minute => (
                                          <option
                                            key={minute}
                                            value={minute}
                                          >
                                            {minute} min
                                          </option>
                                        ))}

                                      </select>

                                    </label>

                                  </div>

                                  {module.hasExam &&
                                    validDuration && (
                                      <p className="mt-2 text-center text-xs font-semibold text-green-700">
                                        Total: {formatExamDuration(duration)}
                                      </p>
                                    )}

                                  {module.hasExam &&
                                    !validDuration && (
                                      <p
                                        id={durationErrorId}
                                        role="alert"
                                        className="mt-2 text-xs text-red-700"
                                      >
                                        Duration must be between
                                        30 minutes and 4 hours
                                        30 minutes, in 30-minute
                                        intervals.
                                      </p>
                                    )}

                                </td>

                                {/* Exam gap days */}

                                <td className="px-4 py-3 align-middle">

                                  <label className="text-xs font-semibold text-[#7a4a1d]">

                                    Days

                                    <input
                                      type="number"
                                      min={0}
                                      max={2147483647}
                                      step={1}
                                      placeholder="Optional"
                                      aria-label={`Exam gap days for ${label}`}
                                      aria-invalid={
                                        module.hasExam &&
                                        !validGap
                                      }
                                      aria-describedby={
                                        module.hasExam &&
                                        !validGap
                                          ? gapErrorId
                                          : undefined
                                      }
                                      disabled={fieldsDisabled}
                                      value={gapDays ?? ""}
                                      onChange={event =>
                                        onChange(
                                          module.moduleId,
                                          {
                                            examGapDays:
                                              event.target.value === ""
                                                ? null
                                                : Number(
                                                    event.target.value
                                                  ),
                                          }
                                        )
                                      }
                                      className={inputClass}
                                    />

                                  </label>

                                  {module.hasExam &&
                                    !validGap && (
                                      <p
                                        id={gapErrorId}
                                        role="alert"
                                        className="mt-2 text-xs text-red-700"
                                      >
                                        Enter a valid non-negative
                                        whole number of days.
                                      </p>
                                    )}

                                </td>

                                {/* Required venue type */}

                                <td className="px-4 py-3 align-middle">

                                  <label className="text-xs font-semibold text-[#7a4a1d]">

                                    Venue type

                                    <select
                                      aria-label={`Required venue type for ${label}`}
                                      disabled={fieldsDisabled}
                                      value={
                                        module.requiredVenueType ?? ""
                                      }
                                      onChange={event =>
                                        onChange(
                                          module.moduleId,
                                          {
                                            requiredVenueType:
                                              VENUE_TYPES.find(
                                                venue =>
                                                  venue.value ===
                                                  event.target.value
                                              )?.value ?? null,
                                          }
                                        )
                                      }
                                      className={inputClass}
                                    >

                                      <option value="">
                                        Any suitable venue
                                      </option>

                                      {VENUE_TYPES.map(venue => (
                                        <option
                                          key={venue.value}
                                          value={venue.value}
                                        >
                                          {venue.label}
                                        </option>
                                      ))}

                                    </select>

                                  </label>

                                </td>

                              </tr>
                            );
                          })}

                        </tbody>

                      </table>

                    </div>

                  </section>
                );
              })}

            </div>

          </section>
        );
      })}

    </div>
  );
}
