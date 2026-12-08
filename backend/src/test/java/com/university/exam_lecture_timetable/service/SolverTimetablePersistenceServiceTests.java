package com.university.exam_lecture_timetable.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.Assignment;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.GroupAllocation;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.VenueAllocation;
import com.university.exam_lecture_timetable.entity.AppUserEntity;
import com.university.exam_lecture_timetable.entity.AuditLogEntity;
import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.EventEntity;
import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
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
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService.PeriodData;
import jakarta.persistence.EntityManager;
import jakarta.persistence.LockModeType;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

class SolverTimetablePersistenceServiceTests {

    // Period 1: one day, morning slots 1..6 (09:00-12:00), evening slots 7..12 (13:30-16:30).
    private static final Map<Long, TimeslotEntity> SLOTS = slots();
    // NCC (140 seats), DO1 (145 seats, unavailable in slot 9), LR2 (60 seats, not for exams).
    private static final VenueEntity NCC = venue(1, "NCC", 140, true);
    private static final VenueEntity DO1 = venue(2, "DO1", 145, true);
    private static final VenueEntity LR2 = venue(3, "LR2", 60, false);

    // ---------- check(): output against the database ----------

    @Test
    void validOutputHasNoProblems() {
        assertEquals(List.of(), SolverTimetablePersistenceService.check(validOutput(), data()));
    }

    @Test
    void outputWithoutATimetableIsNeverSaved() {
        for (String status : List.of("INFEASIBLE", "UNKNOWN", "MODEL_INVALID")) {
            var output = new SolverOutput(status, 1L, List.of(), List.of(), List.of());
            var problems = SolverTimetablePersistenceService.check(output, data());
            assertEquals(1, problems.size());
            assertTrue(problems.getFirst().contains(status));
        }
    }

    @Test
    void outputForAnotherPeriodIsRejected() {
        var output = new SolverOutput("OPTIMAL", 2L, validOutput().assignments(), List.of(), List.of());
        assertHasProblem(output, "for period 2, not 1");
    }

    @Test
    void unknownOrInactiveExamIsRejected() {
        assertHasProblem(output(exam(999, 1, 50, List.of(1L, 2L), room(1, 50, group(11, 50)))),
                "Exam 999 is not an active exam");
    }

    @Test
    void timeslotsMustBeInThePeriodAndFollowEachOther() {
        assertHasProblem(output(exam(101, 1, 50, List.of(1L, 99L), room(1, 50, group(11, 50)))),
                "timeslot 99, which is not in this period");
        // Slot 6 ends at 12:00, slot 7 starts at 13:30: an exam cannot run over the lunch break.
        assertHasProblem(output(exam(101, 1, 50, List.of(6L, 7L), room(1, 50, group(11, 50)))),
                "do not follow each other");
        var wrongStart = new Assignment(101L, 1, 50, "2026-12-01", "09:00", "10:00", 2L, List.of(1L, 2L),
                List.of(room(1, 50, group(11, 50))));
        assertHasProblem(output(wrongStart), "does not start in its first timeslot");
    }

    @Test
    void venueMustExistBeForExamsAndBeAvailable() {
        assertHasProblem(output(exam(101, 1, 50, List.of(1L, 2L), room(42, 50, group(11, 50)))),
                "venue 42, which does not exist");
        assertHasProblem(output(exam(101, 1, 50, List.of(1L, 2L), room(3, 50, group(11, 50)))),
                "LR2: the venue is not available for exams");
        assertHasProblem(output(exam(101, 1, 50, List.of(7L, 8L, 9L), room(2, 50, group(11, 50)))),
                "DO1: the venue is unavailable in timeslot 9");
    }

    @Test
    void examsMayShareAVenueWhileTheyFit() {
        var together = output(
                exam(101, 1, 80, List.of(1L, 2L), room(1, 80, group(11, 80))),
                exam(102, 1, 60, List.of(1L, 2L, 3L), room(1, 60, group(21, 60))));
        assertEquals(List.of(), SolverTimetablePersistenceService.check(together, data()));
    }

    @Test
    void sharedVenueCapacityCountsEveryExamInTheSlot() {
        var tooMany = output(
                exam(101, 1, 80, List.of(1L, 2L), room(1, 80, group(11, 80))),
                exam(102, 1, 61, List.of(2L, 3L), room(1, 61, group(21, 61))));
        assertHasProblem(tooMany, "NCC has 141 students in timeslot 2 but only 140 exam seats");
    }

    @Test
    void seatsAndGroupsMustAddUp() {
        assertHasProblem(output(exam(101, 1, 100, List.of(1L, 2L), room(1, 90, group(11, 90)))),
                "seats 90 students but has 100");
        assertHasProblem(output(exam(101, 1, 90, List.of(1L, 2L), room(1, 90, group(11, 80)))),
                "the groups add up to 80 students, not 90");
        assertHasProblem(output(exam(101, 1, 90, List.of(1L, 2L), room(1, 90, group(77, 90)))),
                "student group 77 does not exist");
    }

    @Test
    void splitDrawingExamHasTwoPartsButAPartOnlyOnce() {
        var split = output(
                exam(103, 1, 145, List.of(1L, 2L, 3L, 4L, 5L, 6L), room(2, 145, group(31, 145))),
                exam(103, 2, 100, List.of(7L, 8L), room(1, 100, group(31, 100))));
        assertEquals(List.of(), SolverTimetablePersistenceService.check(split, data()));

        var twice = output(
                exam(103, 1, 50, List.of(1L, 2L), room(1, 50, group(31, 50))),
                exam(103, 1, 50, List.of(7L, 8L), room(1, 50, group(31, 50))));
        assertHasProblem(twice, "Exam 103 appears more than once");
    }

    @Test
    void readsTheJsonThePythonSolverReturns() throws Exception {
        // Real output of ai-service for tests/fixtures/small_input.json (first two exams), with stats.
        String json = """
                {"status": "OPTIMAL", "periodId": 1, "assignments": [
                  {"requirementId": 102, "part": 1, "studentCount": 380, "date": "2026-12-01",
                   "startTime": "09:00:00", "endTime": "12:00:00", "startTimeslotId": 1,
                   "timeslotIds": [1, 2, 3, 4, 5, 6], "venues": [
                     {"venueId": 2, "allocatedCount": 240, "groups": [
                       {"groupId": 21, "allocatedCount": 60}, {"groupId": 22, "allocatedCount": 180}]},
                     {"venueId": 4, "allocatedCount": 140, "groups": [{"groupId": 21, "allocatedCount": 140}]}]},
                  {"requirementId": 103, "part": 1, "studentCount": 25, "date": "2026-12-01",
                   "startTime": "09:00:00", "endTime": "12:00:00", "startTimeslotId": 1,
                   "timeslotIds": [1, 2, 3, 4, 5, 6], "venues": [
                     {"venueId": 5, "allocatedCount": 25, "groups": [{"groupId": 31, "allocatedCount": 25}]}]}],
                 "unscheduled": [], "diagnostics": [],
                 "stats": {"objectiveValue": 3129123.0, "bestBound": 3129123.0,
                           "solveTimeSeconds": 0.0557, "timeLimitSeconds": 20.0}}
                """;
        var output = tools.jackson.databind.json.JsonMapper.builder().build().readValue(json, SolverOutput.class);

        assertTrue(output.hasTimetable());
        assertEquals(1L, output.periodId());
        assertEquals(2, output.assignments().size());
        var first = output.assignments().getFirst();
        assertEquals(102L, first.requirementId());
        assertEquals(1, first.partNumber());
        assertEquals(List.of(1L, 2L, 3L, 4L, 5L, 6L), first.timeslotIds());
        assertEquals(240, first.venues().getFirst().allocatedCount());
        assertEquals(new GroupAllocation(22L, 180), first.venues().getFirst().groups().get(1));
    }

    // ---------- save(): what is written to the database ----------

    private final EntityManager em = mock(EntityManager.class);
    private final ExamRequirementRepository requirements = mock(ExamRequirementRepository.class);
    private final ExamTimeslotService examTimeslots = mock(ExamTimeslotService.class);
    private final VenueRepository venues = mock(VenueRepository.class);
    private final VenueAvailabilityRepository availability = mock(VenueAvailabilityRepository.class);
    private final StudentGroupRepository groups = mock(StudentGroupRepository.class);
    private final TimetableRepository timetables = mock(TimetableRepository.class);
    private final EventRepository events = mock(EventRepository.class);
    private final AppUserRepository users = mock(AppUserRepository.class);
    private SolverTimetablePersistenceService service;

    @BeforeEach
    void setUp() {
        service = new SolverTimetablePersistenceService(
                em, requirements, examTimeslots, venues, availability, groups, timetables, events, users);

        var period = new CalendarPeriodEntity();
        period.setPeriodId(1L);
        period.setPeriodType("EXAM");
        period.setStartingDate(LocalDate.of(2026, 12, 1));
        period.setEndDate(LocalDate.of(2026, 12, 31));
        when(em.find(CalendarPeriodEntity.class, 1L, LockModeType.PESSIMISTIC_WRITE)).thenReturn(period);
        when(requirements.findActiveByPeriodAndType(1L, RequirementType.EXAM)).thenReturn(
                List.of(requirement(101), requirement(102), requirement(103)));
        when(examTimeslots.examSlots(period)).thenReturn(new ArrayList<>(SLOTS.values()));
        when(venues.findAllById(any())).thenReturn(List.of(NCC, DO1, LR2));
        when(availability.findByTimeslot_DateBetweenAndIsAvailableFalse(period.getStartingDate(), period.getEndDate()))
                .thenReturn(List.of(new VenueAvailabilityEntity(DO1, SLOTS.get(9L), false)));
        when(groups.findAllById(any())).thenReturn(List.of(group(11), group(21), group(31)));
        var admin = new AppUserEntity();
        when(users.findByUsername("admin")).thenReturn(Optional.of(admin));

        var previous = new TimetableEntity();
        previous.setVersionNum(2);
        when(timetables.findFirstByPeriod_PeriodIdAndDepartment_DepartmentIdOrderByVersionNumDesc(1L, null))
                .thenReturn(Optional.of(previous));
        when(timetables.save(any())).thenAnswer(call -> {
            TimetableEntity saved = call.getArgument(0);
            saved.setTimetableId(77L);
            return saved;
        });
        when(em.getReference(eq(EventRequirementEntity.class), anyLong())).thenAnswer(call -> {
            var requirement = new EventRequirementEntity();
            requirement.setRequirementId(call.getArgument(1));
            return requirement;
        });
        when(em.getReference(eq(TimeslotEntity.class), anyLong())).thenAnswer(call -> SLOTS.get((Long) call.getArgument(1)));
        when(em.getReference(eq(VenueEntity.class), anyLong())).thenAnswer(call ->
                List.of(NCC, DO1, LR2).stream().filter(v -> v.getVenueId().equals(call.getArgument(1))).findFirst().orElseThrow());
        when(em.getReference(eq(StudentGroupEntity.class), anyLong())).thenAnswer(call -> group(call.getArgument(1)));
    }

    @Test
    void validOutputIsSavedAsTheNextDraftVersion() {
        var result = service.save(1L, validOutput(), "admin");

        assertTrue(result.saved());
        assertEquals(77L, result.timetableId());
        assertEquals(3, result.version());
        assertEquals(List.of(), result.problems());

        var timetable = ArgumentCaptor.forClass(TimetableEntity.class);
        verify(timetables).save(timetable.capture());
        assertEquals(TimetableStatus.DRAFT, timetable.getValue().getStatus());
        assertEquals(RequirementType.EXAM, timetable.getValue().getTimetableType());
        assertEquals(3, timetable.getValue().getVersionNum());

        var saved = ArgumentCaptor.forClass(EventEntity.class);
        verify(events, times(2)).save(saved.capture());
        EventEntity first = saved.getAllValues().getFirst();
        assertEquals("EXAM", first.getEventType());
        assertEquals(101L, first.getRequirement().getRequirementId());
        assertSame(timetable.getValue(), first.getTimetable());
        // assignment.timeslotIds -> EventSlot
        assertEquals(Set.of(1L, 2L), new HashSet<>(first.getEventSlots().stream()
                .map(slot -> slot.getTimeslot().getTimeslotId()).toList()));
        // assignment.venues[] -> EventAllocation, groups[].allocatedCount -> StudentGroupAllocation
        Map<String, Integer> seating = new HashMap<>();
        for (var allocation : first.getAllocations()) {
            for (var group : allocation.getStudentGroups()) {
                seating.put(allocation.getVenue().getVenueName() + "/" + group.getStudentGroup().getGroupId(),
                        group.getAllocatedCount());
            }
        }
        assertEquals(Map.of("NCC/11", 140, "DO1/11", 60), seating);

        verify(em).persist(any(AuditLogEntity.class));
    }

    @Test
    void infeasibleOutputSavesNothing() {
        var result = service.save(1L, new SolverOutput("INFEASIBLE", 1L, List.of(), List.of(), List.of()), "admin");

        assertFalse(result.saved());
        assertNull(result.version());
        assertFalse(result.problems().isEmpty());
        verify(timetables, never()).save(any());
        verify(events, never()).save(any());
        verify(em, never()).persist(any());
    }

    @Test
    void outputWithProblemsSavesNothing() {
        var tooMany = output(exam(101, 1, 141, List.of(1L, 2L), room(1, 141, group(11, 141))));
        var result = service.save(1L, tooMany, "admin");

        assertFalse(result.saved());
        assertTrue(result.problems().getFirst().contains("only 140 exam seats"));
        verify(timetables, never()).save(any());
        verify(events, never()).save(any());
    }

    @Test
    void unknownPeriodIsRejected() {
        assertThrows(ExamTimetableReviewException.class, () -> service.save(5L, validOutput(), "admin"));
        verify(timetables, never()).save(any());
    }

    // ---------- builders ----------

    /** Exam 101 (200 students) in NCC + DO1 at 09:00, exam 102 (60) in NCC at 13:30. */
    private static SolverOutput validOutput() {
        return output(
                exam(101, 1, 200, List.of(1L, 2L), room(1, 140, group(11, 140)), room(2, 60, group(11, 60))),
                exam(102, 1, 60, List.of(7L, 8L, 9L, 10L), room(1, 60, group(21, 60))));
    }

    private static SolverOutput output(Assignment... assignments) {
        return new SolverOutput("OPTIMAL", 1L, List.of(assignments), List.of(), List.of());
    }

    private static Assignment exam(long rid, int part, int students, List<Long> slotIds, VenueAllocation... rooms) {
        return new Assignment(rid, part, students, "2026-12-01", "09:00", "10:00", slotIds.getFirst(), slotIds,
                List.of(rooms));
    }

    private static VenueAllocation room(long venueId, int students, GroupAllocation... groupAllocations) {
        return new VenueAllocation(venueId, students, List.of(groupAllocations));
    }

    private static GroupAllocation group(long groupId, int students) {
        return new GroupAllocation(groupId, students);
    }

    private static PeriodData data() {
        return new PeriodData(1L, Set.of(101L, 102L, 103L), SLOTS,
                Map.of(1L, NCC, 2L, DO1, 3L, LR2), Set.of(List.of(2L, 9L)), Set.of(11L, 21L, 31L));
    }

    private static void assertHasProblem(SolverOutput output, String expected) {
        var problems = SolverTimetablePersistenceService.check(output, data());
        assertTrue(problems.stream().anyMatch(p -> p.contains(expected)),
                () -> "expected a problem containing '" + expected + "' in " + problems);
    }

    private static Map<Long, TimeslotEntity> slots() {
        Map<Long, TimeslotEntity> slots = new HashMap<>();
        for (int i = 0; i < 12; i++) {
            LocalTime start = i < 6 ? LocalTime.of(9, 0).plusMinutes(30L * i) : LocalTime.of(13, 30).plusMinutes(30L * (i - 6));
            var slot = new TimeslotEntity();
            slot.setTimeslotId(i + 1L);
            slot.setDate(LocalDate.of(2026, 12, 1));
            slot.setStartTime(start);
            slot.setEndTime(start.plusMinutes(30));
            slots.put(slot.getTimeslotId(), slot);
        }
        return slots;
    }

    private static VenueEntity venue(long id, String name, int capacity, boolean forExams) {
        var venue = new VenueEntity();
        venue.setVenueId(id);
        venue.setVenueName(name);
        venue.setExamCapacity(capacity);
        venue.setIsAvailableForExams(forExams);
        return venue;
    }

    private static ExamRequirementEntity requirement(long id) {
        var requirement = new ExamRequirementEntity();
        requirement.setRequirementId(id);
        return requirement;
    }

    private static StudentGroupEntity group(long id) {
        var group = new StudentGroupEntity();
        group.setGroupId(id);
        return group;
    }

    // ---------- builders ----------

    // ---------- open(): a saved draft read back ----------

    /** Saves the output, then opens the saved timetable from the events that save() wrote. */
    private SolverTimetablePersistenceService.SolverDraft saveAndOpen(SolverOutput output) {
        assertTrue(service.save(1L, output, "admin").saved());
        var timetable = ArgumentCaptor.forClass(TimetableEntity.class);
        verify(timetables).save(timetable.capture());
        var saved = ArgumentCaptor.forClass(EventEntity.class);
        verify(events, atLeastOnce()).save(saved.capture());
        timetable.getValue().getEvents().addAll(saved.getAllValues());
        when(timetables.findById(77L)).thenReturn(Optional.of(timetable.getValue()));
        return service.open(1L, 77L);
    }

    @Test
    void savedDraftOpensWithTheSameExamsVenuesAndGroups() {
        var output = validOutput();
        var draft = saveAndOpen(output);

        assertEquals(77L, draft.timetableId());
        assertEquals(3, draft.version());
        assertEquals("DRAFT", draft.status());
        assertEquals(output.assignments().size(), draft.assignments().size());
        for (int i = 0; i < output.assignments().size(); i++) {
            var before = output.assignments().get(i);
            var after = draft.assignments().get(i);
            assertEquals(before.requirementId(), after.requirementId());
            assertEquals(before.partNumber(), after.partNumber());
            assertEquals(before.studentCount(), after.studentCount());
            assertEquals(before.timeslotIds(), after.timeslotIds());
            assertEquals(Set.copyOf(before.venues()), Set.copyOf(after.venues()));
        }
        // Times come from the saved slots: exam 102 uses slots 7..10 (13:30-15:30).
        var second = draft.assignments().get(1);
        assertEquals("2026-12-01", second.date());
        assertEquals("13:30", second.startTime());
        assertEquals("15:30", second.endTime());
        assertEquals(7L, second.startTimeslotId());
    }

    @Test
    void splitDrawingExamAndSharedVenueAreKeptWhenOpened() {
        // Part 2 is listed first on purpose: parts are numbered by start time, not by list order.
        var output = output(
                exam(103, 2, 100, List.of(7L, 8L), room(1, 100, group(31, 100))),
                exam(103, 1, 145, List.of(1L, 2L, 3L), room(2, 145, group(31, 145))),
                exam(101, 1, 40, List.of(7L, 8L), room(1, 40, group(11, 40))));
        var draft = saveAndOpen(output);

        var parts = draft.assignments().stream()
                .map(a -> a.requirementId() + "/" + a.partNumber() + "@" + a.startTimeslotId()).toList();
        assertEquals(List.of("103/1@1", "101/1@7", "103/2@7"), parts);
        // NCC holds exam 101 and part 2 of exam 103 in the same slots (140 seats, 140 students).
        long inNcc = draft.assignments().stream()
                .filter(a -> a.startTimeslotId() == 7L && a.venues().getFirst().venueId() == 1L).count();
        assertEquals(2, inNcc);
    }

    @Test
    void timetableOfAnotherPeriodIsNotOpened() {
        var other = new CalendarPeriodEntity();
        other.setPeriodId(2L);
        var timetable = new TimetableEntity();
        timetable.setPeriod(other);
        timetable.setTimetableType(RequirementType.EXAM);
        when(timetables.findById(5L)).thenReturn(Optional.of(timetable));

        assertThrows(ExamTimetableReviewException.class, () -> service.open(1L, 5L));
        assertThrows(ExamTimetableReviewException.class, () -> service.open(1L, 6L));
    }
}