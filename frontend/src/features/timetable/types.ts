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
export type TimetableStatus = "DRAFT" | "PUBLISHED";
export type DraftVersion = { id: number; version: number; status?: TimetableStatus };
export type Published = { timetableId: number; version: number; status: TimetableStatus; publishedAt: string };
export type VenueSeats = {
  venueId: number;
  allocatedCount: number;
  groups?: { groupId: number; allocatedCount: number }[];
};
/** part: 1 or 2 for the morning / evening part of a split drawing exam; venues: the saved seats per venue. */
export type Assignment = {
  requirementId: number;
  startTimeslotId: number | null;
  venueIds?: number[];
  part?: number | null;
  venues?: VenueSeats[];
};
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
  /** 1 or 2 for a split drawing exam (studentCount is then that part's students), else null. */
  part?: number | null;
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

/**
 * A solver result that is NOT saved yet (the Result tab). found = it can be saved as it is; then
 * assignments + review are its timetable (the shape of a draft preview). problems say why when not found.
 */
export type GeneratedTimetable = {
  found: boolean;
  assignments: Assignment[];
  review: Review;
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
