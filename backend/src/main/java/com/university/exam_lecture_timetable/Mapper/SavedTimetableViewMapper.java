package com.university.exam_lecture_timetable.Mapper;

import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.GroupAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.RoomAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.ScheduledExam;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.Assignment;
import com.university.exam_lecture_timetable.entity.EventAllocationEntity;
import com.university.exam_lecture_timetable.entity.EventEntity;
import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
import com.university.exam_lecture_timetable.entity.ExamRequirementEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import java.time.Duration;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * A saved exam timetable -> the rows of the timetable table, exactly as saved: every exam part with its
 * date, time, seats per venue and per student group. Nothing is recalculated or validated here.
 *
 * <p>The parts and seats come from {@link SolverTimetableMapper#toAssignments}; this adds the module and
 * venue details the table shows. part is 1 or 2 for a split drawing exam and null for a whole exam.
 */
public final class SavedTimetableViewMapper {

    private SavedTimetableViewMapper() {}

    public static List<ScheduledExam> toScheduledExams(Collection<EventEntity> events) {
        Map<Long, EventRequirementEntity> requirements = new HashMap<>();
        Map<Long, VenueEntity> venues = new HashMap<>();
        for (EventEntity event : events) {
            requirements.put(event.getRequirement().getRequirementId(), event.getRequirement());
            for (EventAllocationEntity allocation : event.getAllocations()) {
                venues.put(allocation.getVenue().getVenueId(), allocation.getVenue());
            }
        }

        List<Assignment> parts = SolverTimetableMapper.toAssignments(events);
        Map<Long, Integer> partCount = new HashMap<>();
        parts.forEach(part -> partCount.merge(part.requirementId(), 1, Integer::sum));

        List<ScheduledExam> result = new ArrayList<>();
        for (Assignment part : parts) {
            EventRequirementEntity requirement = requirements.get(part.requirementId());
            var module = requirement.getModule();
            List<RoomAllocation> rooms = new ArrayList<>();
            for (int i = 0; i < part.venues().size(); i++) {
                var seat = part.venues().get(i);
                VenueEntity venue = venues.get(seat.venueId());
                rooms.add(new RoomAllocation(seat.venueId(), venue.getVenueName(), roomLabel(i),
                        venue.getExamCapacity() == null ? 0 : venue.getExamCapacity(), seat.allocatedCount(),
                        seat.groups().stream()
                                .map(group -> new GroupAllocation(group.groupId(), group.allocatedCount()))
                                .toList()));
            }
            boolean split = partCount.get(part.requirementId()) > 1;
            result.add(new ScheduledExam(part.requirementId(), module.getModuleCode(), module.getModuleName(),
                    module.getCurriculum(), durationMinutes(requirement, part), part.studentCount(),
                    part.date(), part.startTime(), part.endTime(), part.timeslotIds(), List.copyOf(rooms),
                    split ? part.partNumber() : null));
        }
        return result;
    }

    /** The exam's set duration; the length of its slots when no duration is stored. */
    private static int durationMinutes(EventRequirementEntity requirement, Assignment part) {
        ExamRequirementEntity exam = requirement.getExamRequirement();
        if (exam != null && exam.getExamDurationMinutes() != null) {
            return exam.getExamDurationMinutes();
        }
        return (int) Duration.between(LocalTime.parse(part.startTime()), LocalTime.parse(part.endTime())).toMinutes();
    }

    private static String roomLabel(int index) {
        return index >= 52 ? "Room " + (index + 1) : (char) ('A' + index / 2) + (index % 2 == 0 ? "-I" : "-II");
    }
}
