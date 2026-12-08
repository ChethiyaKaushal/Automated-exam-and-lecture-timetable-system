package com.university.exam_lecture_timetable.Mapper;

import com.university.exam_lecture_timetable.dto.solver.SolverOutput.Assignment;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.GroupAllocation;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.VenueAllocation;
import com.university.exam_lecture_timetable.entity.EventAllocationEntity;
import com.university.exam_lecture_timetable.entity.EventEntity;
import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
import com.university.exam_lecture_timetable.entity.EventSlotEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupAllocationEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupEntity;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.entity.TimetableEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import jakarta.persistence.EntityManager;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Solver timetable <-> database, both ways.
 * <pre>
 * Assignment (one exam part)  <-> EventEntity
 * timeslotIds                 <-> EventSlotEntity
 * venues[]                    <-> EventAllocationEntity
 * venues[].groups[]           <-> StudentGroupAllocationEntity (allocatedCount)
 * </pre>
 * The part number is not a database column: the parts of one exam are numbered by their start time
 * (the morning part of a split drawing exam is part 1, the evening part is part 2).
 */
public final class SolverTimetableMapper {

    private static final Comparator<TimeslotEntity> SLOT_ORDER =
            Comparator.comparing(TimeslotEntity::getDate).thenComparing(TimeslotEntity::getStartTime);

    private SolverTimetableMapper() {}

    /** Save direction: one exam part of the solver output -> a new event of the timetable. */
    public static EventEntity toEvent(EntityManager em, TimetableEntity timetable, Assignment assignment) {
        var event = new EventEntity();
        event.setTimetable(timetable);
        event.setEventType("EXAM");
        event.setRequirement(em.getReference(EventRequirementEntity.class, assignment.requirementId()));
        for (Long slotId : assignment.timeslotIds()) {
            var slot = new EventSlotEntity();
            slot.setEvent(event);
            slot.setTimeslot(em.getReference(TimeslotEntity.class, slotId));
            event.getEventSlots().add(slot);
        }
        for (var venue : assignment.venues()) {
            var allocation = new EventAllocationEntity();
            allocation.setEvent(event);
            allocation.setVenue(em.getReference(VenueEntity.class, venue.venueId()));
            for (var group : venue.groups()) {
                var seating = new StudentGroupAllocationEntity();
                seating.setEventAllocation(allocation);
                seating.setStudentGroup(em.getReference(StudentGroupEntity.class, group.groupId()));
                seating.setAllocatedCount(group.allocatedCount());
                allocation.getStudentGroups().add(seating);
            }
            event.getAllocations().add(allocation);
        }
        return event;
    }

    /** Open direction: the saved events of a timetable -> exam parts, sorted by date, time and exam. */
    public static List<Assignment> toAssignments(Collection<EventEntity> events) {
        // requirementId -> its events, earliest first (part 1, part 2)
        Map<Long, List<EventEntity>> byExam = new LinkedHashMap<>();
        for (EventEntity event : events) {
            if (!event.getEventSlots().isEmpty()) {
                byExam.computeIfAbsent(event.getRequirement().getRequirementId(), id -> new ArrayList<>()).add(event);
            }
        }
        List<Assignment> result = new ArrayList<>();
        for (var parts : byExam.values()) {
            parts.sort(Comparator.comparing(SolverTimetableMapper::firstSlot, SLOT_ORDER));
            for (int i = 0; i < parts.size(); i++) {
                result.add(toAssignment(parts.get(i), i + 1));
            }
        }
        result.sort(Comparator.comparing(Assignment::date).thenComparing(Assignment::startTime)
                .thenComparing(Assignment::requirementId).thenComparing(Assignment::partNumber));
        return result;
    }

    private static Assignment toAssignment(EventEntity event, int part) {
        List<TimeslotEntity> slots = event.getEventSlots().stream()
                .map(EventSlotEntity::getTimeslot).sorted(SLOT_ORDER).toList();
        TimeslotEntity first = slots.getFirst();
        TimeslotEntity last = slots.getLast();
        List<VenueAllocation> venues = event.getAllocations().stream()
                .sorted(Comparator.comparing(allocation -> allocation.getVenue().getVenueId()))
                .map(SolverTimetableMapper::toVenue)
                .toList();
        int students = venues.stream().mapToInt(VenueAllocation::allocatedCount).sum();
        return new Assignment(event.getRequirement().getRequirementId(), part, students,
                first.getDate().toString(), first.getStartTime().toString(), last.getEndTime().toString(),
                first.getTimeslotId(), slots.stream().map(TimeslotEntity::getTimeslotId).toList(), venues);
    }

    private static VenueAllocation toVenue(EventAllocationEntity allocation) {
        List<GroupAllocation> groups = allocation.getStudentGroups().stream()
                .map(seating -> new GroupAllocation(seating.getStudentGroup().getGroupId(), seating.getAllocatedCount()))
                .sorted(Comparator.comparing(GroupAllocation::groupId))
                .toList();
        int students = groups.stream().mapToInt(GroupAllocation::allocatedCount).sum();
        return new VenueAllocation(allocation.getVenue().getVenueId(), students, groups);
    }

    private static TimeslotEntity firstSlot(EventEntity event) {
        return event.getEventSlots().stream().map(EventSlotEntity::getTimeslot).min(SLOT_ORDER).orElseThrow();
    }
}