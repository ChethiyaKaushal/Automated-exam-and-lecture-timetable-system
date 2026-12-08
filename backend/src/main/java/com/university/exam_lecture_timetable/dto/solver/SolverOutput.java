package com.university.exam_lecture_timetable.dto.solver;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import java.util.List;

/**
 * Result of the Python solver (ai-service/app/schemas/solver_output.py), as received by Spring Boot.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record SolverOutput(
        String status,
        Long periodId,
        List<Assignment> assignments,
        List<UnscheduledExam> unscheduled,
        List<Diagnostic> diagnostics
) {
    /** OPTIMAL and FEASIBLE are the only statuses that carry a timetable. */
    public boolean hasTimetable() {
        return "OPTIMAL".equals(status) || "FEASIBLE".equals(status);
    }

    /** One exam part: a whole exam, or the morning (1) / evening (2) part of a split drawing exam. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Assignment(
            Long requirementId,
            Integer part,
            int studentCount,
            String date,
            String startTime,
            String endTime,
            Long startTimeslotId,
            List<Long> timeslotIds,
            List<VenueAllocation> venues
    ) {
        public int partNumber() {
            return part == null ? 1 : part;
        }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record VenueAllocation(Long venueId, int allocatedCount, List<GroupAllocation> groups) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record GroupAllocation(Long groupId, int allocatedCount) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record UnscheduledExam(Long requirementId, String message) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Diagnostic(String code, String source, String message, List<Long> requirementIds) {}
}