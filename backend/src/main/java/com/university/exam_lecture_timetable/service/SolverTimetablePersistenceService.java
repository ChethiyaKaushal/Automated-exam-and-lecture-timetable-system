package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.Mapper.SolverTimetableMapper;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.Assignment;
import com.university.exam_lecture_timetable.entity.AppUserEntity;
import com.university.exam_lecture_timetable.entity.AuditLogEntity;
import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.ExamRequirementEntity;
import com.university.exam_lecture_timetable.entity.RequirementType;
import com.university.exam_lecture_timetable.entity.StudentGroupEntity;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.entity.TimetableEntity;
import com.university.exam_lecture_timetable.entity.TimetableStatus;
import com.university.exam_lecture_timetable.entity.VenueAvailabilityEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import com.university.exam_lecture_timetable.exception.ExamTimetableReviewException;
import com.university.exam_lecture_timetable.repository.AppUserRepository;
import com.university.exam_lecture_timetable.repository.EventRepository;
import com.university.exam_lecture_timetable.repository.ExamRequirementRepository;
import com.university.exam_lecture_timetable.repository.StudentGroupRepository;
import com.university.exam_lecture_timetable.repository.TimetableRepository;
import com.university.exam_lecture_timetable.repository.VenueAvailabilityRepository;
import com.university.exam_lecture_timetable.repository.VenueRepository;
import jakarta.persistence.EntityManager;
import jakarta.persistence.LockModeType;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Saves a solver timetable (SolverOutput) as a new DRAFT exam timetable, and opens it again.
 *
 * <p>The output is first checked against the database. Only an output without problems is saved, and
 * everything is saved in one transaction. The mapping itself is in SolverTimetableMapper.
 * Outputs with status INFEASIBLE, UNKNOWN or MODEL_INVALID are never saved.
 */
@Service
public class SolverTimetablePersistenceService {

    private final EntityManager em;
    private final ExamRequirementRepository examRequirements;
    private final ExamTimeslotService examTimeslots;
    private final VenueRepository venues;
    private final VenueAvailabilityRepository availability;
    private final StudentGroupRepository groups;
    private final TimetableRepository timetables;
    private final EventRepository events;
    private final AppUserRepository users;

    public SolverTimetablePersistenceService(
            EntityManager em, ExamRequirementRepository examRequirements, ExamTimeslotService examTimeslots,
            VenueRepository venues, VenueAvailabilityRepository availability, StudentGroupRepository groups,
            TimetableRepository timetables, EventRepository events, AppUserRepository users
    ) {
        this.em = em;
        this.examRequirements = examRequirements;
        this.examTimeslots = examTimeslots;
        this.venues = venues;
        this.availability = availability;
        this.groups = groups;
        this.timetables = timetables;
        this.events = events;
        this.users = users;
    }

    /** timetableId and version are null when nothing was saved; problems then says why. */
    public record SaveResult(Long timetableId, Integer version, List<String> problems) {
        public boolean saved() {
            return timetableId != null;
        }
    }

    /** A saved solver draft read back from the database, in the solver output format. */
    public record SolverDraft(Long timetableId, Integer version, String status, List<Assignment> assignments) {}

    /** The database facts an output is checked against. */
    record PeriodData(
            long periodId,
            Set<Long> activeRequirementIds,
            Map<Long, TimeslotEntity> slots,
            Map<Long, VenueEntity> venues,
            Set<List<Long>> unavailable,
            Set<Long> groupIds
    ) {}

    /**
     * Checks a solver output against the database without saving anything: the same checks as save().
     * An empty list means the output could be saved as it is.
     */
    @Transactional(readOnly = true)
    public List<String> check(long periodId, SolverOutput output) {
        if (output == null) {
            throw new ExamTimetableReviewException("Send the solver output to check.");
        }
        var period = em.find(CalendarPeriodEntity.class, periodId);
        if (period == null || !"EXAM".equalsIgnoreCase(period.getPeriodType())) {
            throw new ExamTimetableReviewException("Select a valid exam period.");
        }
        return check(output, load(period, output));
    }

    @Transactional
    public SaveResult save(long periodId, SolverOutput output, String username) {
        if (output == null) {
            throw new ExamTimetableReviewException("Send the solver output to save.");
        }
        // Lock the period so two saves cannot get the same version number.
        var period = em.find(CalendarPeriodEntity.class, periodId, LockModeType.PESSIMISTIC_WRITE);
        if (period == null || !"EXAM".equalsIgnoreCase(period.getPeriodType())) {
            throw new ExamTimetableReviewException("Select a valid exam period.");
        }

        List<String> problems = check(output, load(period, output));
        if (!problems.isEmpty()) {
            return new SaveResult(null, null, problems);
        }

        AppUserEntity admin = users.findByUsername(username)
                .orElseThrow(() -> new ExamTimetableReviewException("The authenticated admin account no longer exists."));
        int version = timetables.findFirstByPeriod_PeriodIdAndDepartment_DepartmentIdOrderByVersionNumDesc(periodId, null)
                .map(t -> t.getVersionNum() + 1).orElse(1);
        var timetable = new TimetableEntity();
        timetable.setPeriod(period);
        timetable.setVersionNum(version);
        timetable.setTimetableType(RequirementType.EXAM);
        timetable.setStatus(TimetableStatus.DRAFT);
        timetable.setCreatedByUser(admin);
        timetables.save(timetable);

        for (Assignment assignment : output.assignments()) {
            events.save(SolverTimetableMapper.toEvent(em, timetable, assignment));
        }

        var audit = new AuditLogEntity();
        audit.setAction("EXAM_SOLVER_TIMETABLE_SAVED");
        audit.setEntryType("TIMETABLE");
        audit.setEntityId(String.valueOf(timetable.getTimetableId()));
        audit.setUser(admin);
        audit.setDetails("Version " + version + "; solver status " + output.status() + "; "
                + output.assignments().size() + " exam parts; "
                + (output.unscheduled() == null ? 0 : output.unscheduled().size()) + " unscheduled exams");
        em.persist(audit);
        return new SaveResult(timetable.getTimetableId(), version, List.of());
    }

    /**
     * Opens a saved exam timetable of the period with every exam part, venue and student group
     * exactly as they were saved (shared venues and split drawing exams included).
     */
    @Transactional(readOnly = true)
    public SolverDraft open(long periodId, long timetableId) {
        var timetable = timetables.findById(timetableId)
                .filter(t -> t.getPeriod().getPeriodId().equals(periodId))
                .filter(t -> t.getDepartment() == null && t.getTimetableType() == RequirementType.EXAM)
                .orElseThrow(() -> new ExamTimetableReviewException("Timetable not found for this exam period."));
        return new SolverDraft(timetable.getTimetableId(), timetable.getVersionNum(), timetable.getStatus().name(),
                SolverTimetableMapper.toAssignments(timetable.getEvents()));
    }

    private PeriodData load(CalendarPeriodEntity period, SolverOutput output) {
        long periodId = period.getPeriodId();
        List<Assignment> assignments = output.assignments() == null ? List.of() : output.assignments();
        Set<Long> venueIds = new HashSet<>();
        Set<Long> groupIds = new HashSet<>();
        for (Assignment assignment : assignments) {
            for (var venue : nullToEmpty(assignment.venues())) {
                venueIds.add(venue.venueId());
                for (var group : nullToEmpty(venue.groups())) {
                    groupIds.add(group.groupId());
                }
            }
        }
        venueIds.remove(null);
        groupIds.remove(null);

        Set<Long> active = examRequirements.findActiveByPeriodAndType(periodId, RequirementType.EXAM).stream()
                .map(ExamRequirementEntity::getRequirementId)
                .collect(Collectors.toSet());
        // The exam sessions of the shared grid, the same slots the solver input got.
        Map<Long, TimeslotEntity> slots = examTimeslots.examSlots(period).stream()
                .collect(Collectors.toMap(TimeslotEntity::getTimeslotId, Function.identity()));
        Map<Long, VenueEntity> venueById = venues.findAllById(venueIds).stream()
                .collect(Collectors.toMap(VenueEntity::getVenueId, Function.identity()));
        Set<List<Long>> unavailable = new HashSet<>();
        for (VenueAvailabilityEntity row : availability.findByTimeslot_DateBetweenAndIsAvailableFalse(
                period.getStartingDate(), period.getEndDate())) {
            unavailable.add(List.of(row.getId().getVenueId(), row.getId().getTimeslotId()));
        }
        Set<Long> knownGroups = groups.findAllById(groupIds).stream()
                .map(StudentGroupEntity::getGroupId)
                .collect(Collectors.toSet());
        return new PeriodData(periodId, active, slots, venueById, unavailable, knownGroups);
    }

    /**
     * Everything that must hold before a solver timetable is saved. Returns one message per problem;
     * an empty list means the output may be saved.
     */
    static List<String> check(SolverOutput output, PeriodData data) {
        List<String> problems = new ArrayList<>();
        if (!output.hasTimetable()) {
            problems.add("The solver returned " + output.status() + ", so there is no timetable to save.");
            return problems;
        }
        if (output.periodId() == null || output.periodId() != data.periodId()) {
            problems.add("The solver output is for period " + output.periodId() + ", not " + data.periodId() + ".");
        }
        List<Assignment> assignments = nullToEmpty(output.assignments());
        if (assignments.isEmpty()) {
            problems.add("The solver output has no exams to save.");
        }

        Set<List<Long>> seenParts = new HashSet<>();
        // (venueId, timeslotId) -> students seated there by all exams together
        Map<List<Long>, Integer> seated = new HashMap<>();
        for (Assignment a : assignments) {
            String exam = "Exam " + a.requirementId() + (a.partNumber() > 1 ? " part " + a.partNumber() : "");
            if (!seenParts.add(List.of(a.requirementId() == null ? -1 : a.requirementId(), (long) a.partNumber()))) {
                problems.add(exam + " appears more than once.");
            }
            if (!data.activeRequirementIds().contains(a.requirementId())) {
                problems.add(exam + " is not an active exam of this period.");
            }
            checkSlots(a, exam, data, problems);
            checkVenues(a, exam, data, problems, seated);
        }

        for (var entry : seated.entrySet()) {
            VenueEntity venue = data.venues().get(entry.getKey().get(0));
            if (venue != null && venue.getExamCapacity() != null && entry.getValue() > venue.getExamCapacity()) {
                problems.add(venue.getVenueName() + " has " + entry.getValue() + " students in timeslot "
                        + entry.getKey().get(1) + " but only " + venue.getExamCapacity() + " exam seats.");
            }
        }
        return problems;
    }

    private static void checkSlots(Assignment a, String exam, PeriodData data, List<String> problems) {
        List<Long> slotIds = nullToEmpty(a.timeslotIds());
        if (slotIds.isEmpty()) {
            problems.add(exam + " has no timeslots.");
            return;
        }
        if (!slotIds.getFirst().equals(a.startTimeslotId())) {
            problems.add(exam + " does not start in its first timeslot.");
        }
        TimeslotEntity previous = null;
        for (Long slotId : slotIds) {
            TimeslotEntity slot = data.slots().get(slotId);
            if (slot == null) {
                problems.add(exam + " uses timeslot " + slotId + ", which is not in this period.");
                return;
            }
            // The slots of one exam part follow each other on one day (no gap, no lunch break).
            if (previous != null && (!previous.getDate().equals(slot.getDate())
                    || !previous.getEndTime().equals(slot.getStartTime()))) {
                problems.add(exam + " uses timeslots that do not follow each other.");
                return;
            }
            previous = slot;
        }
    }

    private static void checkVenues(
            Assignment a, String exam, PeriodData data, List<String> problems, Map<List<Long>, Integer> seated
    ) {
        var allocations = nullToEmpty(a.venues());
        if (allocations.isEmpty()) {
            problems.add(exam + " has no venue.");
            return;
        }
        int seatedTotal = 0;
        Set<Long> seenVenues = new HashSet<>();
        for (var allocation : allocations) {
            VenueEntity venue = data.venues().get(allocation.venueId());
            if (venue == null) {
                problems.add(exam + " uses venue " + allocation.venueId() + ", which does not exist.");
                continue;
            }
            String where = exam + " in " + venue.getVenueName();
            if (!seenVenues.add(venue.getVenueId())) {
                problems.add(exam + " lists " + venue.getVenueName() + " more than once.");
            }
            if (!Boolean.TRUE.equals(venue.getIsAvailableForExams())) {
                problems.add(where + ": the venue is not available for exams.");
            }
            if (allocation.allocatedCount() <= 0) {
                problems.add(where + ": the number of students must be positive.");
            }
            int groupTotal = 0;
            for (var group : nullToEmpty(allocation.groups())) {
                if (!data.groupIds().contains(group.groupId())) {
                    problems.add(where + ": student group " + group.groupId() + " does not exist.");
                }
                groupTotal += group.allocatedCount();
            }
            if (groupTotal != allocation.allocatedCount()) {
                problems.add(where + ": the groups add up to " + groupTotal + " students, not "
                        + allocation.allocatedCount() + ".");
            }
            seatedTotal += allocation.allocatedCount();
            for (Long slotId : nullToEmpty(a.timeslotIds())) {
                if (data.unavailable().contains(List.of(venue.getVenueId(), slotId))) {
                    problems.add(where + ": the venue is unavailable in timeslot " + slotId + ".");
                }
                seated.merge(List.of(venue.getVenueId(), slotId), allocation.allocatedCount(), Integer::sum);
            }
        }
        if (seatedTotal != a.studentCount()) {
            problems.add(exam + " seats " + seatedTotal + " students but has " + a.studentCount() + ".");
        }
    }

    private static <T> List<T> nullToEmpty(List<T> list) {
        return list == null ? List.of() : list;
    }
}