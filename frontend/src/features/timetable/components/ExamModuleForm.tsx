
"use client";

import { useEffect, useState } from "react";
import { Lock } from "lucide-react";

import type {
  ExamModuleRow,
  ExamVenueType,
  Semester,
} from "@/features/timetable/types";

import {
  formatSemesterName,
} from "@/features/timetable/utils/formatSemesterName";

import {
  splitDuration,
  toTotalMinutes,
  isValidExamDuration,
} from "@/features/timetable/utils/examDuration";

import { venueApi } from "@/features/timetable/venueApi";

type Props = {
  semesters: Semester[];
  modules: ExamModuleRow[];
  disabled: boolean;
  onSelectAll: (selected: boolean) => void;
  // Shared paper groups: each group is a list of module ids that sit the same paper.
  sharedGroups: number[][];
  onSharedGroupsChange: (groups: number[][]) => void;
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

// Duration typed as hours and minutes: both empty = no duration; minutes are kept to 0-59.
function typedDuration(hoursText: string, minutesText: string): number | null {
  if (hoursText.trim() === "" && minutesText.trim() === "") return null;
  const hours = Math.max(0, Math.trunc(Number(hoursText || 0)));
  const minutes = Math.min(59, Math.max(0, Math.trunc(Number(minutesText || 0))));
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return null;
  return toTotalMinutes(hours, minutes);
}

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
  "w-full rounded-lg border border-[#d9c59f] bg-white p-2 text-sm disabled:bg-slate-100";

const getDepartmentName = (module: ExamModuleRow) =>
  module.departmentName?.trim() || "Unnamed department";

export default function ExamModuleForm({
  semesters,
  modules,
  disabled,
  onChange,
  onSelectAll,
  sharedGroups,
  onSharedGroupsChange,
}: Props) {
  // Modules ticked in the Shared paper column, waiting for Add.
  const [picked, setPicked] = useState<number[]>([]);

  // Groups ticked in the groups list, waiting for Remove.
  const [pickedGroups, setPickedGroups] = useState<string[]>([]);

  const [sharedError, setSharedError] = useState("");

  // Venue types that have at least one exam venue (null = unknown, show all).
  const [examVenueTypes, setExamVenueTypes] =
    useState<ExamVenueType[] | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    venueApi
      .list(controller.signal)
      .then(venues => {
        const types = new Set(
          venues
            .filter(
              venue =>
                venue.isAvailableForExams &&
                (venue.examCapacity ?? 0) > 0
            )
            .map(venue => venue.venueType)
        );

        const usable = VENUE_TYPES
          .map(venue => venue.value)
          .filter(type => types.has(type));

        setExamVenueTypes(usable.length ? usable : null);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setExamVenueTypes(null);
        }
      });

    return () => controller.abort();
  }, []);

  const moduleById = new Map(
    modules.map(module => [module.moduleId, module])
  );

  const groupOf = new Map<number, number>();

  sharedGroups.forEach((group, index) =>
    group.forEach(moduleId => groupOf.set(moduleId, index))
  );

  const groupKey = (group: number[]) => group.join("-");

  // Only ticked modules that still have an exam and are not in a group yet.
  const pickedNow = picked.filter(
    moduleId =>
      moduleById.get(moduleId)?.hasExam &&
      !groupOf.has(moduleId)
  );

  const describe = (moduleId: number) => {
    const row = moduleById.get(moduleId);

    if (!row) return `Module ${moduleId}`;

    return row.curriculum
      ? `${row.moduleCode} (${row.curriculum})`
      : row.moduleCode;
  };

  function togglePick(moduleId: number, checked: boolean) {
    setSharedError("");
    setPicked(current =>
      checked
        ? [...current, moduleId]
        : current.filter(id => id !== moduleId)
    );
  }

  function addGroup() {
    if (pickedNow.length < 2) {
      setSharedError(
        "Tick at least two modules that have an exam, then click Add."
      );
      return;
    }

    const venueTypes = new Set(
      pickedNow.map(
        moduleId =>
          moduleById.get(moduleId)?.requiredVenueType ?? null
      )
    );

    if (venueTypes.size > 1) {
      setSharedError(
        "Modules in a shared paper group must have the same required venue type."
      );
      return;
    }

    onSharedGroupsChange([...sharedGroups, pickedNow]);
    setPicked([]);
    setSharedError("");
  }

  function removePickedGroups() {
    onSharedGroupsChange(
      sharedGroups.filter(
        group => !pickedGroups.includes(groupKey(group))
      )
    );
    setPickedGroups([]);
  }

  const venueOptions = (current: ExamVenueType | null | undefined) =>
    VENUE_TYPES.filter(
      venue =>
        examVenueTypes === null ||
        examVenueTypes.includes(venue.value) ||
        venue.value === current
    );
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

            <div className="space-y-4 bg-[#fcf9f2] p-2 sm:p-3">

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
                        className="w-full min-w-[1000px] table-fixed text-left text-sm"
                      >

                        <colgroup>
                          <col className="w-[8%]" />
                          <col />
                          <col className="w-[7%]" />
                          <col className="w-[6%]" />
                          <col className="w-[16%]" />
                          <col className="w-[9%]" />
                          <col className="w-[14%]" />
                          <col className="w-[11%]" />
                        </colgroup>

                        <thead className="border-b border-[#ebdcb9] bg-[#fbf7ee] text-xs text-[#7a4a1d]">

                          <tr>
                            <th scope="col" className="px-3 py-3">
                              Module code
                            </th>

                            <th scope="col" className="px-3 py-3">
                              Module name
                            </th>

                            <th scope="col" className="px-3 py-3">
                              Curriculum
                            </th>

                            <th scope="col" className="px-3 py-3 text-center">
                              Has exam
                            </th>

                            <th scope="col" className="px-3 py-3 text-center">
                              Exam duration
                            </th>

                            <th scope="col" className="px-3 py-3">
                              Exam days gap
                            </th>

                            <th scope="col" className="px-3 py-3">
                              Required venue type
                              <span className="block text-[10px] font-normal text-[#7a4a1d]">
                                Only for exams that need fixed rooms
                              </span>
                            </th>

                            <th scope="col" className="px-3 py-3">
                              <div className="flex items-center justify-between gap-2">
                                <span>Shared paper</span>

                                <button
                                  type="button"
                                  onClick={addGroup}
                                  disabled={disabled || pickedNow.length < 2}
                                  title="Make a shared paper group from the ticked modules"
                                  className="rounded-md bg-[#4b2a0a] px-2 py-1 text-[11px] font-semibold text-white disabled:opacity-40"
                                >
                                  Add
                                </button>
                              </div>
                            </th>
                          </tr>

                        </thead>

                        <tbody className="divide-y divide-[#ebdcb9]">

                          {departmentModules.map(module => {
                            const label =
                              `${module.moduleCode}, ${module.moduleName}, ${heading}`;

                            const duration =
                              module.examDurationMinutes;

                            const { hours, minutes } =
                              splitDuration(duration ?? 0);

                            const hoursText =
                              duration == null ? "" : String(hours);

                            const minutesText =
                              duration == null ? "" : String(minutes);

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
                                  className="px-3 py-3 align-middle font-semibold text-[#4b2a0a] [overflow-wrap:anywhere]"
                                >
                                  {module.moduleCode}
                                </th>

                                <td className="px-3 py-3 align-middle [overflow-wrap:anywhere]">
                                  {module.moduleName}
                                </td>

                                <td className="px-3 py-3 align-middle text-xs text-slate-500 [overflow-wrap:anywhere]">
                                  {module.curriculum || "-"}
                                </td>

                                {/* Has exam */}

                                <td className="px-3 py-3 text-center align-middle">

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

                                <td className="px-3 py-3 align-middle">

                                  <div className="grid grid-cols-2 gap-2">

                                    <label className="flex items-center gap-1">
                                      <input
                                        type="number"
                                        inputMode="numeric"
                                        min={0}
                                        max={4}
                                        step={1}
                                        placeholder="-"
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
                                        value={hoursText}
                                        onChange={event =>
                                          onChange(
                                            module.moduleId,
                                            {
                                              examDurationMinutes:
                                                typedDuration(
                                                  event.target.value,
                                                  minutesText
                                                ),
                                            }
                                          )
                                        }
                                        className={inputClass}
                                      />
                                      <span className="text-xs text-slate-500">h</span>
                                    </label>

                                    <label className="flex items-center gap-1">
                                      <input
                                        type="number"
                                        inputMode="numeric"
                                        min={0}
                                        max={59}
                                        step={1}
                                        placeholder="-"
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
                                        value={minutesText}
                                        onChange={event =>
                                          onChange(
                                            module.moduleId,
                                            {
                                              examDurationMinutes:
                                                typedDuration(
                                                  hoursText,
                                                  event.target.value
                                                ),
                                            }
                                          )
                                        }
                                        className={inputClass}
                                      />
                                      <span className="text-xs text-slate-500">min</span>
                                    </label>

                                  </div>


                                  {module.hasExam &&
                                    !validDuration && (
                                      <p
                                        id={durationErrorId}
                                        role="alert"
                                        className="mt-2 text-xs text-red-700"
                                      >
                                        Enter a duration between
                                        30 minutes and 4 hours
                                        30 minutes (for example
                                        0 h 45 min).
                                      </p>
                                    )}

                                </td>

                                {/* Exam gap days */}

                                <td className="px-3 py-3 align-middle">

                              <input
                                      type="number"
                                      min={0}
                                      max={2147483647}
                                      step={1}
                                      placeholder="None"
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

                                <td className="px-3 py-3 align-middle">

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
                                        Any venue
                                      </option>

                                      {venueOptions(module.requiredVenueType).map(venue => (
                                        <option
                                          key={venue.value}
                                          value={venue.value}
                                        >
                                          {venue.label}
                                        </option>
                                      ))}

                                    </select>


                                </td>

                                {/* Shared paper */}

                                <td className="px-3 py-3 align-middle">

                                  {groupOf.has(module.moduleId) ? (
                                    <span
                                      title="Remove the group below to change it"
                                      className="inline-flex items-center gap-1 rounded-full bg-[#f4e7c8] px-2 py-1 text-xs font-semibold text-[#4b2a0a]"
                                    >
                                      <Lock
                                        className="h-3 w-3"
                                        aria-hidden="true"
                                      />
                                      Group {(groupOf.get(module.moduleId) ?? 0) + 1}
                                    </span>
                                  ) : (
                                    <input
                                      type="checkbox"
                                      aria-label={`Add ${label} to a shared paper group`}
                                      disabled={fieldsDisabled}
                                      checked={
                                        module.hasExam &&
                                        picked.includes(module.moduleId)
                                      }
                                      onChange={event =>
                                        togglePick(
                                          module.moduleId,
                                          event.target.checked
                                        )
                                      }
                                      className="h-4 w-4 accent-[#4b2a0a]"
                                    />
                                  )}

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

      {/* Shared paper groups */}

      <section
        aria-labelledby="shared-paper-groups-heading"
        className="rounded-2xl border border-[#d9c59f] bg-white p-4 sm:p-5"
      >

        <div className="flex flex-wrap items-center justify-between gap-3">

          <div>
            <h3
              id="shared-paper-groups-heading"
              className="text-base font-bold text-[#4b2a0a]"
            >
              Shared paper groups
            </h3>

            <p className="mt-1 text-xs text-slate-600">
              Tick the modules that sit the same paper in the
              Shared paper column and click Add. Modules in a
              group start at the same time. Groups are not saved
              to the server yet.
            </p>
          </div>

          <button
            type="button"
            onClick={removePickedGroups}
            disabled={disabled || !pickedGroups.length}
            className="rounded-lg border border-[#d9c59f] px-3 py-2 text-xs font-semibold text-[#7a4a1d] hover:bg-[#fbf7ee] disabled:opacity-40"
          >
            Remove selected
          </button>

        </div>

        {sharedError && (
          <p
            role="alert"
            className="mt-3 text-xs text-red-700"
          >
            {sharedError}
          </p>
        )}

        {!sharedGroups.length ? (
          <p className="mt-3 text-sm text-slate-500">
            No shared paper groups yet.
          </p>
        ) : (
          <ul className="mt-3 space-y-2">

            {sharedGroups.map((group, index) => {
              const key = groupKey(group);

              return (
                <li key={key}>

                  <label className="flex cursor-pointer flex-wrap items-center gap-3 rounded-lg border border-[#ebdcb9] bg-[#fcf9f2] px-3 py-2 text-sm">

                    <input
                      type="checkbox"
                      disabled={disabled}
                      checked={pickedGroups.includes(key)}
                      onChange={event =>
                        setPickedGroups(current =>
                          event.target.checked
                            ? [...current, key]
                            : current.filter(item => item !== key)
                        )
                      }
                      className="h-4 w-4 accent-[#4b2a0a]"
                    />

                    <span className="font-semibold text-[#4b2a0a]">
                      Group {index + 1}:
                    </span>

                    <span>{group.map(describe).join(", ")}</span>

                  </label>

                </li>
              );
            })}

          </ul>
        )}

      </section>

    </div>
  );
}
