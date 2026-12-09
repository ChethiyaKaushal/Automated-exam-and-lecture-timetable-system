package com.university.exam_lecture_timetable.dto.request;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.util.List;

/**
 * One exam (or one part of a split drawing exam) placed at a start time.
 *
 * <ul>
 *   <li>venueIds: the venues to use; the review shares out the students over their free seats.</li>
 *   <li>part: 1 or 2 for the morning / evening part of a split drawing exam; null for a whole exam.
 *       A split exam sent with one start only gets its second part in the next session of that day.</li>
 *   <li>venues: the exact seats per venue (and per student group), as a saved solver draft has them.</li>
 * </ul>
 */
public record StartAssignment(
        Long requirementId, Long startTimeslotId,
        @JsonInclude(JsonInclude.Include.NON_NULL) List<Long> venueIds,
        @JsonInclude(JsonInclude.Include.NON_NULL) Integer part,
        @JsonInclude(JsonInclude.Include.NON_NULL) List<VenueSeats> venues
) {
    public StartAssignment(Long requirementId, Long startTimeslotId) {
        this(requirementId, startTimeslotId, null, null, null);
    }

    public StartAssignment(Long requirementId, Long startTimeslotId, List<Long> venueIds) {
        this(requirementId, startTimeslotId, venueIds, null, null);
    }

    public record VenueSeats(
            Long venueId, int allocatedCount,
            @JsonInclude(JsonInclude.Include.NON_NULL) List<GroupSeats> groups
    ) {}

    public record GroupSeats(Long groupId, int allocatedCount) {}
}
