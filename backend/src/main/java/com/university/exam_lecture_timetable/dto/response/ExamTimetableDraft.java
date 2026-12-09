package com.university.exam_lecture_timetable.dto.response;

import java.util.List;

public final class ExamTimetableDraft {

    private ExamTimetableDraft() {}

    public record Draft(
            Long periodId, String status, boolean studentMembershipsComplete, boolean allExamsPlaced,
            List<ScheduledExam> exams, List<UnscheduledExam> unscheduledExams
    ) {}

    /**
     * One placed exam. part is 1 or 2 for the morning / evening part of a split drawing exam (studentCount is
     * then the students of that part) and null for a whole exam.
     */
    public record ScheduledExam(
            Long requirementId, String moduleCode, String moduleName, String curriculum,
            int durationMinutes, int studentCount, String date, String startTime, String endTime,
            List<Long> timeslotIds, List<RoomAllocation> venues, Integer part
    ) {
        public ScheduledExam(
                Long requirementId, String moduleCode, String moduleName, String curriculum,
                int durationMinutes, int studentCount, String date, String startTime, String endTime,
                List<Long> timeslotIds, List<RoomAllocation> venues
        ) {
            this(requirementId, moduleCode, moduleName, curriculum, durationMinutes, studentCount, date, startTime,
                    endTime, timeslotIds, venues, null);
        }
    }

    public record RoomAllocation(
            Long venueId, String venueName, String allocationLabel, int examCapacity, int allocatedCount,
            List<GroupAllocation> groups
    ) {}

    public record GroupAllocation(Long groupId, int allocatedCount) {}

    public record UnscheduledExam(Long requirementId, String moduleCode, String moduleName, String curriculum,
                                 String reason) {}
}
