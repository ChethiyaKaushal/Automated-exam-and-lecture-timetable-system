export type AcademicYear = { academicYear: string };

export type Semester = { semesterId: number; semesterName: string };

export type Module = {
  moduleId: number;
  moduleCode: string;
  moduleName: string;
  curriculum: string;
  semesterId: number;
  semesterName: string;
  departmentId: number;
  departmentName: string;
};

export type ExamVenueType =
  | "LECTURE_HALL"
  | "COMPUTER_CENTER"
  | "AUDITORIUM"
  | "LECTURE_THEATRE"
  | "DRAWING_OFFICE";

export type ExamModuleRow = Module & {
  hasExam: boolean;
  // Empty until the module is marked as having an exam.
  examDurationMinutes: number | null;
  examGapDays?: number | null;
  requiredVenueType?: ExamVenueType | null;
};
export type SolverEngine = "gurobi" | "cp-sat";
export type Engine = "gemini" | "java" | SolverEngine;

export type ExamPeriod = {
  periodId: number;
  name: string | null;
  start: string;
  end: string;
};

export type Timeslot = { id: number; date: string; time: string };
export type DraftVersion = { id: number; version: number };
export type Assignment = { requirementId: number; startTimeslotId: number | null; venueIds?: number[] };
export type ExamSetup = {
  period: ExamPeriod;
  exams: { moduleId: number; enabled: boolean; durationMinutes: number; semester: string }[];
  slots: Timeslot[];
  drafts: DraftVersion[];
};

export type ScheduledExam = {
  requirementId: number;
  moduleCode: string;
  moduleName: string;
  curriculum: string;
  durationMinutes: number;
  studentCount: number;
  date: string;
  startTime: string;
  endTime: string;
  venues: { venueId: number; venueName: string; allocatedCount: number; examCapacity: number }[];
};

export type ReviewIssue = {
  severity: "ERROR" | "WARNING";
  code: string;
  description: string;
  requirementIds: number[];
};

export type Review = {
  valid: boolean;
  studentMembershipsComplete: boolean;
  issues: ReviewIssue[];
  exams: ScheduledExam[];
};

export type Preview = { assignments: Assignment[]; review: Review };
export type SavedDraft = { timetableId: number; version: number; review: Review };

/** Result of the solver pipeline (DB -> ai-service -> saved draft). timetableId is null when nothing was saved. */
export type GeneratedDraft = {
  timetableId: number | null;
  version: number | null;
  problems: string[];
  solverStatus: string | null;
  solver: string | null;
  explanation: string | null;
  steps: string[];
};

export type SolverDraftAssignment = {
  requirementId: number;
  part: number | null;
  studentCount: number;
  date: string;
  startTime: string;
  endTime: string;
  startTimeslotId: number;
  timeslotIds: number[];
  venues: { venueId: number; allocatedCount: number; groups: { groupId: number; allocatedCount: number }[] }[];
};

export type SolverDraft = { timetableId: number; version: number; status: string; assignments: SolverDraftAssignment[] };
