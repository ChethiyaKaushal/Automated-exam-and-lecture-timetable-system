package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.dto.ExamSchedulingInput;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.entity.*;
import com.university.exam_lecture_timetable.exception.ExamTimetableReviewException;
import com.university.exam_lecture_timetable.repository.*;
import com.university.exam_lecture_timetable.repository.StudentGroupRepository.ModuleGroupMember;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.*;
import java.util.stream.Collectors;

@Service
public class ExamSchedulingInputService {

    private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(ExamSchedulingInputService.class);

    private final CalendarPeriodRepository periodRepository;
    private final ExamRequirementRepository examRepository;
    private final StudentGroupRepository groupRepository;
    private final ExamTimeslotService examTimeslots;
    private final VenueRepository venueRepository;
    private final VenueAvailabilityRepository availabilityRepository;
    private final EventAllocationRepository allocationRepository;
    private final ExamConflictService conflictService;


    public ExamSchedulingInputService(
            CalendarPeriodRepository periodRepository,
            ExamRequirementRepository examRepository,
            StudentGroupRepository groupRepository,
            ExamTimeslotService examTimeslots,
            VenueRepository venueRepository,
            VenueAvailabilityRepository availabilityRepository,
            EventAllocationRepository allocationRepository,
            ExamConflictService conflictService
    ) {
        this.periodRepository = periodRepository;
        this.examRepository = examRepository;
        this.groupRepository = groupRepository;
        this.examTimeslots = examTimeslots;
        this.venueRepository = venueRepository;
        this.availabilityRepository = availabilityRepository;
        this.allocationRepository = allocationRepository;
        this.conflictService = conflictService;
    }

    @Transactional(readOnly = true)
    public ExamSchedulingInput load(Long periodId) {
        return prepare(periodId, false).input();
    }

    @Transactional(readOnly = true)
    public DraftInput loadDraft(Long periodId) {
        return prepare(periodId, true);
    }

    /**
     * The solver contract links requiredVenueType and fixedAssignments: an exam with a required type
     * must list the venues it may use, all of that type. There is no table of chosen venues per exam
     * yet, so every eligible venue of the required type is allowed and the solver picks among them.
     */
    static List<SolverInput.FixedAssignment> buildFixedAssignments(
            List<SolverInput.Exam> exams, List<SolverInput.Venue> venues
    ) {
        List<SolverInput.FixedAssignment> result = new ArrayList<>();
        for (SolverInput.Exam exam : exams) {
            if (exam.requiredVenueType() == null) {
                continue;
            }
            List<Long> venueIds = venues.stream()
                    .filter(venue -> venue.venueType() == exam.requiredVenueType())
                    .map(SolverInput.Venue::venueId)
                    .toList();
            if (venueIds.isEmpty()) {
                throw new ExamTimetableReviewException(exam.moduleCode() + " (" + exam.curriculum() + ") needs a "
                        + exam.requiredVenueType() + " venue, but none is available for exams.");
            }
            result.add(new SolverInput.FixedAssignment(exam.requirementId(), venueIds));
        }
        return List.copyOf(result);
    }

    private static SolverInput.Exam toSolverExam(ExamRequirementEntity requirement, ExamSchedulingInput.Exam exam) {
        var module = requirement.getRequirement().getModule();
        Integer gapDays = requirement.getExamGapDays();
        if (gapDays != null && gapDays < 0) {
            throw new ExamTimetableReviewException(
                    "Exam requirement " + exam.requirementId() + " has a negative exam gap.");
        }
        return new SolverInput.Exam(
                exam.requirementId(), exam.moduleId(), exam.moduleCode(), exam.moduleName(), exam.curriculum(),
                module.getDepartment() == null ? null : module.getDepartment().getDepartmentId(),
                module.getSemester() == null ? null : module.getSemester().getSemesterId(),
                exam.durationMinutes(),
                gapDays == null ? 0 : gapDays,
                requirement.getRequiredVenueType(),
                exam.studentCount(),
                exam.groups().stream().map(group -> new SolverInput.Group(group.groupId(), group.studentCount())).toList());
    }

    private CalendarPeriodEntity findPeriod(Long periodId) {
        if (periodId == null || periodId <= 0) {
            throw new ExamTimetableReviewException("A positive exam period ID is required.");
        }
        return periodRepository.findById(periodId)
                .orElseThrow(() -> new ExamTimetableReviewException("Unknown calendar period " + periodId + "."));
    }


    private List<ExamWithStudents> loadExams(
            List<ExamRequirementEntity> requirements, boolean allowIncompleteMembership
    ) {
        List<Long> moduleIds = requirements.stream()
                .map(exam -> exam.getRequirement().getModule().getModuleId())
                .distinct()
                .toList();
        Map<Long, Map<Long, GroupMembers>> groupsByModule = new HashMap<>();
        for (ModuleGroupMember row : groupRepository.findMembersByModuleIds(moduleIds)) {
            GroupMembers group = groupsByModule
                    .computeIfAbsent(row.getModuleId(), ignored -> new TreeMap<>())
                    .computeIfAbsent(row.getGroupId(), ignored -> new GroupMembers(row.getGroupSize(), new HashSet<>()));
            if (row.getStudentId() != null) {
                group.studentIds().add(row.getStudentId());
            }
        }
        return requirements.stream()
                .map(exam -> toExamInput(exam, groupsByModule, allowIncompleteMembership))
                .toList();
    }

    private ExamWithStudents toExamInput(
            ExamRequirementEntity exam, Map<Long, Map<Long, GroupMembers>> groupsByModule,
            boolean allowIncompleteMembership
    ) {
        Long requirementId = exam.getRequirementId();
        Integer duration = exam.getExamDurationMinutes();
        if (duration == null || duration <= 0) {
            throw new ExamTimetableReviewException("Exam requirement " + requirementId + " needs a positive duration.");
        }

        var module = exam.getRequirement().getModule();
        Map<Long, GroupMembers> groups = groupsByModule.get(module.getModuleId());
        if (groups == null || groups.isEmpty()) {
            throw new ExamTimetableReviewException("Module " + module.getModuleId() + " has no student groups.");
        }

        Set<Long> studentIds = new HashSet<>();
        List<ExamSchedulingInput.Group> examGroups = new ArrayList<>();
        int studentCount = 0;
        boolean membershipComplete = true;
        for (var entry : groups.entrySet()) {
            Long groupId = entry.getKey();
            GroupMembers group = entry.getValue();
            int memberCount = group.studentIds().size();
            Integer declaredSize = group.declaredSize();
            if (declaredSize == null || declaredSize <= 0 || memberCount > declaredSize
                    || (!allowIncompleteMembership && memberCount != declaredSize)) {
                throw new ExamTimetableReviewException(
                        "Student group " + groupId + " needs a complete, nonempty membership matching group_size.");
            }
            for (Long studentId : group.studentIds()) {
                if (!studentIds.add(studentId)) {
                    throw new ExamTimetableReviewException(
                            "Student groups for exam requirement " + requirementId
                                    + " share members. Assign each student to one group for this exam.");
                }
            }
            examGroups.add(new ExamSchedulingInput.Group(groupId, declaredSize));
            studentCount += declaredSize;
            membershipComplete &= memberCount == declaredSize;
        }

        var input = new ExamSchedulingInput.Exam(
                requirementId, module.getModuleId(), module.getModuleCode(), module.getModuleName(),
                module.getCurriculum(), duration, studentCount, List.copyOf(examGroups));
        Set<Long> groupIds = new HashSet<>(groups.keySet());
        return new ExamWithStudents(input, studentIds, groupIds, membershipComplete);
    }

    private List<ExamSchedulingInput.Slot> loadSlots(CalendarPeriodEntity period) {
        Long periodId = period.getPeriodId();
        // Only the exam sessions of the shared grid (see ExamTimeslotService), already in time order.
        var slots = examTimeslots.examSlots(period);
        if (slots.isEmpty()) {
            throw new ExamTimetableReviewException("No exam timeslots exist for period " + periodId
                    + ". Check the period dates, holidays and the time slot grid.");
        }
        for (TimeslotEntity slot : slots) {
            if (slot.getDate() == null || slot.getStartTime() == null || slot.getEndTime() == null
                    || !slot.getEndTime().isAfter(slot.getStartTime())) {
                throw new ExamTimetableReviewException("Timeslot " + slot.getTimeslotId() + " has invalid date or times.");
            }
        }
        var notLoaded = examTimeslots.monthsWithoutImportedHolidays(period);
        if (!notLoaded.isEmpty()) {
            log.warn("Exam period {}: no public holidays are loaded for {}. Exams may be placed on a Poya day "
                    + "or public holiday; check the holiday table before generating.", periodId, notLoaded);
        }
        List<LocalDate> missing = missingExamDays(period, slots);
        if (!missing.isEmpty()) {
            throw new ExamTimetableReviewException("These exam days have no time slots: " + missing
                    + ". Create the time slot grid for these dates first.");
        }
        return slots.stream()
                .sorted(Comparator.comparing(TimeslotEntity::getDate)
                        .thenComparing(TimeslotEntity::getStartTime)
                        .thenComparing(TimeslotEntity::getTimeslotId))
                .map(slot -> new ExamSchedulingInput.Slot(
                        slot.getTimeslotId(), slot.getDate().toString(),
                        slot.getStartTime().toString(), slot.getEndTime().toString()))
                .toList();
    }

    // Exam days (Monday-Saturday) in the period that have no exam slot (a gap in the grid),
    // ignoring days that have no slots because they are holidays (examSlots already dropped them).
    private List<LocalDate> missingExamDays(CalendarPeriodEntity period, List<TimeslotEntity> slots) {
        Set<LocalDate> withSlots = slots.stream().map(TimeslotEntity::getDate).collect(Collectors.toSet());
        Set<LocalDate> holidays = examTimeslots.holidayDates(period);
        List<LocalDate> missing = new ArrayList<>();
        for (LocalDate date = period.getStartingDate(); !date.isAfter(period.getEndDate()); date = date.plusDays(1)) {
            if (ExamTimeslotService.isExamDay(date) && !holidays.contains(date) && !withSlots.contains(date)) {
                missing.add(date);
            }
        }
        return missing;
    }

    // Venue blocks in the period's dates, only for the exam slots the solver gets.
    private List<VenueAvailabilityEntity> blockedRows(CalendarPeriodEntity period, Set<Long> slotIds) {
        return availabilityRepository
                .findByTimeslot_DateBetweenAndIsAvailableFalse(period.getStartingDate(), period.getEndDate())
                .stream()
                .filter(row -> slotIds.contains(row.getId().getTimeslotId()))
                .toList();
    }

    private List<ExamSchedulingInput.Venue> loadVenues(CalendarPeriodEntity period, Set<Long> slotIds) {
        Long periodId = period.getPeriodId();
        int slotCount = slotIds.size();
        Map<Long, List<Long>> blockedSlots = new HashMap<>();
        for (VenueAvailabilityEntity row : blockedRows(period, slotIds)) {
            blockedSlots.computeIfAbsent(row.getId().getVenueId(), ignored -> new ArrayList<>())
                    .add(row.getId().getTimeslotId());
        }
        List<ExamSchedulingInput.Venue> venues = venueRepository.findByIsAvailableForExamsTrue().stream()
                .filter(venue -> venue.getExamCapacity() != null && venue.getExamCapacity() > 0)
                .sorted(Comparator.comparing(VenueEntity::getVenueId))
                .map(venue -> new ExamSchedulingInput.Venue(
                        venue.getVenueId(), venue.getVenueName(), venue.getExamCapacity(),
                        blockedSlots.getOrDefault(venue.getVenueId(), List.of()).stream().sorted().toList()))
                .filter(venue -> venue.unavailableTimeslotIds().size() < slotCount)
                .toList();
        if (venues.isEmpty()) {
            throw new ExamTimetableReviewException("No eligible exam venues are available in period " + periodId + ".");
        }
        return venues;
    }

    private List<ExamSchedulingInput.Conflict> findStudentConflicts(List<ExamWithStudents> exams) {
        List<ExamSchedulingInput.Conflict> conflicts = new ArrayList<>();
        for (int first = 0; first < exams.size(); first++) {
            ExamWithStudents left = exams.get(first);
            for (int second = first + 1; second < exams.size(); second++) {
                ExamWithStudents right = exams.get(second);
                if (!Collections.disjoint(left.studentIds(), right.studentIds())
                        || !Collections.disjoint(left.groupIds(), right.groupIds())) {
                    conflicts.add(new ExamSchedulingInput.Conflict(
                            left.exam().requirementId(), right.exam().requirementId()));
                }
            }
        }
        return List.copyOf(conflicts);
    }

    private record GroupMembers(Integer declaredSize, Set<Long> studentIds) {}

    public record DraftInput(ExamSchedulingInput input, boolean membershipComplete) {}

    private record ExamWithStudents(
            ExamSchedulingInput.Exam exam, Set<Long> studentIds, Set<Long> groupIds, boolean membershipComplete
    ) {}


    //=================================New method - mapper========================================

    private List<ExamRequirementEntity> findRequirements(Long periodId) {
        List<ExamRequirementEntity> requirements =
                examRepository.findActiveByPeriodAndType(
                        periodId, RequirementType.EXAM);
        if (requirements.isEmpty()) {
            throw new ExamTimetableReviewException("No active exam requirements are assigned to period " + periodId + ".");
        }
        return requirements;
    }

    private DraftInput prepare(Long periodId, boolean allowIncompleteMembership) {
        CalendarPeriodEntity period = findPeriod(periodId);
        List<ExamRequirementEntity> requirements = findRequirements(periodId);

        List<ExamWithStudents> exams = loadExams(requirements, allowIncompleteMembership);
        List<ExamSchedulingInput.Slot> slots = loadSlots(period);
        List<ExamSchedulingInput.Venue> venues = loadVenues(period, slots.stream()
                .map(ExamSchedulingInput.Slot::timeslotId).collect(Collectors.toSet()));
        var input = new ExamSchedulingInput(
                periodId, exams.stream().map(ExamWithStudents::exam).toList(),
                slots, venues, findStudentConflicts(exams));
        return new DraftInput(input, exams.stream().allMatch(ExamWithStudents::membershipComplete));
    }

    /**
     * Builds the request for the Python CP-SAT solver (ai-service/app/schemas/solver_input.py).
     *
     * <ul>
     *   <li>Exams with hasExam = false are left out (filtered in the repository query).</li>
     *   <li>Venues with isAvailableForExams = false are left out completely.</li>
     *   <li>unavailableTimeslotIds = slots marked unavailable + slots already booked by other saved events.</li>
     *   <li>conflictPairs come from student_module_enrollment (see ExamConflictService).</li>
     *   <li>sharedExamGroups: active exams with the same sharedGroupNo (shared papers); groups with fewer
     *       than two active exams are left out. Student conflicts inside a group are dropped, because
     *       the exams of a group must start together.</li>
     *   <li>fixedAssignments: every exam with a requiredVenueType gets all venues of that type.</li>
     * </ul>
     */
    @Transactional(readOnly = true)
    public SolverInput loadSolverInput(Long periodId) {
        CalendarPeriodEntity period = findPeriod(periodId);
        List<ExamRequirementEntity> requirements = findRequirements(periodId);

        // Group sizes are what the solver needs; group membership only fed the old clash check.
        List<ExamWithStudents> loaded = loadExams(requirements, true);
        List<SolverInput.Exam> exams = new ArrayList<>();
        Map<Long, List<Long>> requirementIdsByModule = new TreeMap<>();
        for (int i = 0; i < requirements.size(); i++) {
            exams.add(toSolverExam(requirements.get(i), loaded.get(i).exam()));
            requirementIdsByModule
                    .computeIfAbsent(exams.get(i).moduleId(), ignored -> new ArrayList<>())
                    .add(exams.get(i).requirementId());
        }
        Set<Long> requirementIds = exams.stream().map(SolverInput.Exam::requirementId).collect(Collectors.toSet());

        List<SolverInput.Slot> slots = loadSlots(period).stream()
                .map(slot -> new SolverInput.Slot(slot.timeslotId(), slot.date(), slot.startTime(), slot.endTime()))
                .toList();
        List<SolverInput.Venue> venues = loadSolverVenues(period, slots.stream()
                .map(SolverInput.Slot::timeslotId).collect(Collectors.toSet()), requirementIds);

        Set<Long> semesterIds = period.getSemesters().stream()
                .map(SemesterEntity::getSemesterId)
                .collect(Collectors.toSet());
        List<SolverInput.SharedExamGroup> sharedGroups = sharedGroups(requirements);
        Map<Long, Integer> groupOf = new HashMap<>();
        for (int i = 0; i < sharedGroups.size(); i++) {
            for (Long id : sharedGroups.get(i).requirementIds()) {
                groupOf.put(id, i);
            }
        }
        // A conflict pair inside a shared paper group contradicts "start together", so it is dropped.
        List<SolverInput.ConflictPair> conflictPairs =
                conflictService.findConflictPairs(requirementIdsByModule, semesterIds).stream()
                        .filter(pair -> groupOf.get(pair.firstRequirementId()) == null
                                || !groupOf.get(pair.firstRequirementId()).equals(groupOf.get(pair.secondRequirementId())))
                        .toList();

        return new SolverInput(periodId, List.copyOf(exams), slots, venues,
                conflictPairs, sharedGroups, buildFixedAssignments(exams, venues));
    }

    // Shared paper groups of the active exams, in group-number order, each with at least two exams.
    static List<SolverInput.SharedExamGroup> sharedGroups(List<ExamRequirementEntity> requirements) {
        Map<Integer, List<Long>> byGroup = new TreeMap<>();
        for (ExamRequirementEntity requirement : requirements) {
            if (requirement.getSharedGroupNo() != null) {
                byGroup.computeIfAbsent(requirement.getSharedGroupNo(), ignored -> new ArrayList<>())
                        .add(requirement.getRequirementId());
            }
        }
        return byGroup.values().stream()
                .filter(ids -> ids.size() >= 2)
                .map(ids -> new SolverInput.SharedExamGroup(ids.stream().sorted().toList()))
                .toList();
    }

    private List<SolverInput.Venue> loadSolverVenues(
            CalendarPeriodEntity period, Set<Long> slotIds, Set<Long> scheduledRequirementIds) {
        Long periodId = period.getPeriodId();
        int slotCount = slotIds.size();
        Map<Long, Set<Long>> blocked = new HashMap<>();
        for (VenueAvailabilityEntity row : blockedRows(period, slotIds)) {
            blocked.computeIfAbsent(row.getId().getVenueId(), ignored -> new TreeSet<>())
                    .add(row.getId().getTimeslotId());
        }
        for (var booked : allocationRepository.findBookedSlots(
                period.getStartingDate(), period.getEndDate(), scheduledRequirementIds, TimetableStatus.ARCHIVED)) {
            // Bookings outside the exam sessions (e.g. a 07:00 lecture) do not concern the solver.
            if (!slotIds.contains(booked.getTimeslotId())) {
                continue;
            }
            blocked.computeIfAbsent(booked.getVenueId(), ignored -> new TreeSet<>())
                    .add(booked.getTimeslotId());
        }
        List<SolverInput.Venue> venues = venueRepository.findByIsAvailableForExamsTrue().stream()
                .filter(venue -> venue.getExamCapacity() != null && venue.getExamCapacity() > 0)
                .sorted(Comparator.comparing(VenueEntity::getVenueId))
                .map(venue -> new SolverInput.Venue(
                        venue.getVenueId(), venue.getVenueName(), venue.getVenueType(), venue.getExamCapacity(),
                        venue.getPriority() == null ? 1 : venue.getPriority(),
                        List.copyOf(blocked.getOrDefault(venue.getVenueId(), Set.of()))))
                // A venue that is blocked in every slot can never be used.
                .filter(venue -> venue.unavailableTimeslotIds().size() < slotCount)
                .toList();
        if (venues.isEmpty()) {
            throw new ExamTimetableReviewException("No eligible exam venues are available in period " + periodId + ".");
        }
        return venues;
    }
}
