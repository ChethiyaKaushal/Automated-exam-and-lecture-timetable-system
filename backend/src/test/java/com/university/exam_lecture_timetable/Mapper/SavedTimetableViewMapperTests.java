package com.university.exam_lecture_timetable.Mapper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.ScheduledExam;
import com.university.exam_lecture_timetable.entity.EventAllocationEntity;
import com.university.exam_lecture_timetable.entity.EventEntity;
import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
import com.university.exam_lecture_timetable.entity.EventSlotEntity;
import com.university.exam_lecture_timetable.entity.ExamRequirementEntity;
import com.university.exam_lecture_timetable.entity.ModuleEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupAllocationEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupEntity;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** The table shows a saved timetable exactly as saved: parts, times and seats per venue and group. */
class SavedTimetableViewMapperTests {

    private static final LocalDate DAY = LocalDate.of(2027, 1, 4);
    private final VenueEntity do1 = venue(1, "DO1", 145);
    private final VenueEntity do2 = venue(2, "DO2", 145);
    private final VenueEntity lr1 = venue(3, "LR1", 40);

    @Test
    void savedPartsVenuesAndGroupSeatsAreShownAsSaved() {
        var drawing = requirement(10, "ME1201", "Engineering Drawing", 180);
        var small = requirement(20, "CE5252", "Remote sensing and GIS", 120);
        var other = requirement(30, "IS1402", "Mathematical Fundamentals", 120);
        var events = List.of(
                // The split drawing exam: morning part (290) and evening part (256), same day.
                event(drawing, LocalTime.of(9, 0), 6, Map.of(do1, Map.of(100L, 145), do2, Map.of(100L, 145))),
                event(drawing, LocalTime.of(13, 30), 6, Map.of(do1, Map.of(100L, 145), do2, Map.of(100L, 111))),
                // Two exams share LR1 at 09:00.
                event(small, LocalTime.of(9, 0), 4, Map.of(lr1, Map.of(200L, 3))),
                event(other, LocalTime.of(9, 0), 4, Map.of(lr1, Map.of(300L, 1))));

        List<ScheduledExam> rows = SavedTimetableViewMapper.toScheduledExams(events);

        assertEquals(4, rows.size());
        var morning = rows.stream().filter(r -> r.moduleCode().equals("ME1201") && r.startTime().equals("09:00"))
                .findFirst().orElseThrow();
        var evening = rows.stream().filter(r -> r.moduleCode().equals("ME1201") && r.startTime().equals("13:30"))
                .findFirst().orElseThrow();
        assertEquals(1, morning.part());
        assertEquals(290, morning.studentCount());
        assertEquals(2, evening.part());
        assertEquals(256, evening.studentCount());
        assertEquals("16:30", evening.endTime());
        assertEquals(180, evening.durationMinutes());

        var gis = rows.stream().filter(r -> r.moduleCode().equals("CE5252")).findFirst().orElseThrow();
        assertNull(gis.part(), "a whole exam has no part number");
        assertEquals(3, gis.studentCount());
        assertEquals("LR1", gis.venues().getFirst().venueName());
        assertEquals(3, gis.venues().getFirst().allocatedCount(), "the saved seats, not a recalculated fill");
        assertEquals(40, gis.venues().getFirst().examCapacity());
        assertEquals(DAY.toString(), gis.date());
        assertEquals("Remote sensing and GIS", gis.moduleName());
        assertEquals("C-23", gis.curriculum());
    }

    private static VenueEntity venue(long id, String name, int capacity) {
        var venue = new VenueEntity();
        venue.setVenueId(id);
        venue.setVenueName(name);
        venue.setExamCapacity(capacity);
        return venue;
    }

    private static EventRequirementEntity requirement(long id, String code, String name, int minutes) {
        var module = new ModuleEntity();
        module.setModuleCode(code);
        module.setModuleName(name);
        module.setCurriculum("C-23");
        var exam = new ExamRequirementEntity();
        exam.setExamDurationMinutes(minutes);
        var requirement = new EventRequirementEntity();
        requirement.setRequirementId(id);
        requirement.setModule(module);
        requirement.setExamRequirement(exam);
        return requirement;
    }

    /** An event of `slots` 30-minute slots from `start`, with seats per venue and group (groupId -> count). */
    private static EventEntity event(EventRequirementEntity requirement, LocalTime start, int slots,
                                     Map<VenueEntity, Map<Long, Integer>> seats) {
        var event = new EventEntity();
        event.setRequirement(requirement);
        for (int i = 0; i < slots; i++) {
            var slot = new TimeslotEntity();
            LocalTime time = start.plusMinutes(30L * i);
            slot.setTimeslotId(1000L * requirement.getRequirementId() + time.getHour() * 100 + time.getMinute());
            slot.setDate(DAY);
            slot.setStartTime(time);
            slot.setEndTime(time.plusMinutes(30));
            var eventSlot = new EventSlotEntity();
            eventSlot.setEvent(event);
            eventSlot.setTimeslot(slot);
            event.getEventSlots().add(eventSlot);
        }
        seats.forEach((venue, groups) -> {
            var allocation = new EventAllocationEntity();
            allocation.setEvent(event);
            allocation.setVenue(venue);
            groups.forEach((groupId, count) -> {
                var group = new StudentGroupEntity();
                group.setGroupId(groupId);
                var seat = new StudentGroupAllocationEntity();
                seat.setEventAllocation(allocation);
                seat.setStudentGroup(group);
                seat.setAllocatedCount(count);
                allocation.getStudentGroups().add(seat);
            });
            event.getAllocations().add(allocation);
        });
        return event;
    }
}
