package com.university.exam_lecture_timetable.validation;

import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.request.StartAssignment.GroupSeats;
import com.university.exam_lecture_timetable.dto.request.StartAssignment.VenueSeats;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.GroupAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.RoomAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.ScheduledExam;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Issue;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Review;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.ConflictPair;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.ConflictType;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Exam;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Group;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Slot;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Venue;
import com.university.exam_lecture_timetable.entity.VenueType;
import com.university.exam_lecture_timetable.service.ExamSchedulingInputService;
import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeMap;
import org.springframework.stereotype.Component;

/**
 * Checks a manually edited timetable (and the Gemini / Java scheduler drafts) with the same hard rules as
 * the solver in ai-service, on the same data the solver gets ({@link ExamSchedulingInputService#loadSolverInput}).
 * Opening a saved timetable does not check rules ({@link #savedTimetable}); solver results are checked by
 * the ai-service and, against the database, when they are saved.
 *
 * <p>Errors (the timetable cannot be saved):
 * <ul>
 *   <li>H1: an exam has one start (a split drawing exam: one per part). An exam without a start is a
 *       warning, because the solver may leave a few exams unscheduled.</li>
 *   <li>H2/H3: an exam part fits inside one exam session (consecutive slots, no break); a duration that
 *       is not a whole number of 30-minute slots books the next whole slot.</li>
 *   <li>H4: a split drawing exam sits part 1 in the first session and part 2 in the second session of
 *       one day. An exam is split when it needs drawing offices and they seat fewer than its students.</li>
 *   <li>H6: exams sharing a repeat student (NO_TIME_OVERLAP) are not in the same session; a split exam
 *       blocks its whole day.</li>
 *   <li>H7: exams sharing a proper student (DIFFERENT_DAY) are on different days.</li>
 *   <li>H8: the exam gap days before an exam, for the side with proper students.</li>
 *   <li>H9: the exams of a shared paper group start in the same slot.</li>
 *   <li>Venues: every student seated; one venue may hold several exams up to its exam capacity per slot;
 *       no blocked or booked venue; an exam with a required venue type only uses venues of that type;
 *       V-4: on the day of such an exam, the typed venues it uses are not used by exams without a type.</li>
 * </ul>
 * Warnings (soft rules, saving is allowed): S-a proper pair on consecutive days, S-d repeat pair on one day.
 */
@Component
public class ExamTimetableReviewValidator {

    private static final Comparator<Venue> FILL_ORDER = Comparator.comparingInt(Venue::priority)
            .thenComparing(Comparator.comparingInt(Venue::examCapacity).reversed())
            .thenComparing(Venue::venueId);

    private final ExamSchedulingInputService inputs;

    public ExamTimetableReviewValidator(ExamSchedulingInputService inputs) {
        this.inputs = inputs;
    }

    public Review review(Long periodId, List<StartAssignment> assignments) {
        return review(inputs.loadSolverInput(periodId), assignments);
    }

    public static Review review(SolverInput input, List<StartAssignment> assignments) {
        return new Check(input).run(assignments == null ? List.of() : assignments);
    }

    /**
     * A saved timetable as it is, without any rule check (rules are checked only for manual edits).
     * Only the soft "exams close together" notes are added, with the same text as in a review:
     * a repeat-student pair on one day (SAME_DAY_WORKLOAD) and a proper pair on consecutive days (ADJACENT_DAYS).
     */
    public Review savedTimetable(Long periodId, List<ScheduledExam> exams) {
        return closeExams(inputs.loadSolverInput(periodId), exams);
    }

    public static Review closeExams(SolverInput input, List<ScheduledExam> exams) {
        Map<Long, ScheduledExam> firstPart = new HashMap<>();
        for (ScheduledExam exam : exams) {
            firstPart.merge(exam.requirementId(), exam,
                    (a, b) -> (a.date() + "T" + a.startTime()).compareTo(b.date() + "T" + b.startTime()) <= 0 ? a : b);
        }
        List<Issue> issues = new ArrayList<>();
        for (ConflictPair pair : input.conflictPairs()) {
            ScheduledExam a = firstPart.get(pair.firstRequirementId());
            ScheduledExam b = firstPart.get(pair.secondRequirementId());
            if (a == null || b == null) {
                continue;
            }
            long days = Math.abs(ChronoUnit.DAYS.between(LocalDate.parse(a.date()), LocalDate.parse(b.date())));
            String both = label(a) + " and " + label(b);
            List<Long> ids = List.of(a.requirementId(), b.requirementId());
            if (pair.conflictType() == ConflictType.DIFFERENT_DAY && days == 1) {
                issues.add(new Issue("WARNING", "ADJACENT_DAYS", both + " share proper students and are on"
                        + " consecutive days. Consider leaving a day between them.", ids));
            } else if (pair.conflictType() == ConflictType.NO_TIME_OVERLAP && days == 0) {
                issues.add(new Issue("WARNING", "SAME_DAY_WORKLOAD", both + " share a student and are on the"
                        + " same day. Consider spacing them out.", ids));
            }
        }
        return new Review(true, true, List.copyOf(issues), exams);
    }

    private static String label(ScheduledExam exam) {
        return exam.moduleCode() + " " + exam.moduleName() + " (" + exam.curriculum() + ")";
    }

    /** One review run. */
    private static final class Check {

        private final SolverInput input;
        private final Map<Long, Exam> exams = new LinkedHashMap<>();
        private final Map<Long, Venue> venues = new LinkedHashMap<>();
        private final Map<Long, Set<Long>> typedVenues = new HashMap<>();
        private final Sessions sessions;
        private final List<Issue> issues = new ArrayList<>();
        /** requirementId -> its placed parts (one, or two for a split exam). */
        private final Map<Long, List<Part>> placed = new LinkedHashMap<>();

        Check(SolverInput input) {
            this.input = input;
            input.exams().forEach(exam -> exams.put(exam.requirementId(), exam));
            input.venues().forEach(venue -> venues.put(venue.venueId(), venue));
            input.fixedAssignments().forEach(fixed -> typedVenues.put(fixed.requirementId(), Set.copyOf(fixed.venueIds())));
            sessions = new Sessions(input.timeslots());
        }

        Review run(List<StartAssignment> assignments) {
            placeExams(assignments);
            checkConflicts();
            checkSharedStarts();
            List<ScheduledExam> scheduled = seatExams();
            boolean valid = issues.stream().noneMatch(issue -> "ERROR".equals(issue.severity()));
            // Student clashes come from the confirmed enrollments, as for the solver.
            return new Review(valid, true, List.copyOf(issues), scheduled);
        }

        // ---------- H1-H4: starts ----------

        private void placeExams(List<StartAssignment> assignments) {
            Map<Long, List<StartAssignment>> byExam = new LinkedHashMap<>();
            for (StartAssignment assignment : assignments) {
                if (assignment == null || assignment.requirementId() == null) {
                    error("INVALID_ASSIGNMENT", "Each edit needs an exam and a start time.");
                } else if (!exams.containsKey(assignment.requirementId())) {
                    error("UNKNOWN_OR_REPEATED_EXAM", "Exam " + assignment.requirementId()
                            + " is not an active exam of this period.", assignment.requirementId());
                } else {
                    byExam.computeIfAbsent(assignment.requirementId(), id -> new ArrayList<>()).add(assignment);
                }
            }
            for (Exam exam : exams.values()) {
                var given = byExam.getOrDefault(exam.requirementId(), List.of()).stream()
                        .filter(assignment -> assignment.startTimeslotId() != null).toList();
                if (given.isEmpty()) {
                    // The solver may leave a few exams unscheduled; editing the rest must still be possible.
                    warning("MISSING_EXAM", label(exam) + " has no assigned time yet. Place it before publishing.",
                            exam.requirementId());
                } else if (splitSeats(exam) == null) {
                    placeWhole(exam, given);
                } else {
                    placeSplit(exam, given);
                }
            }
        }

        private void placeWhole(Exam exam, List<StartAssignment> given) {
            Long id = exam.requirementId();
            if (given.size() > 1) {
                error("UNKNOWN_OR_REPEATED_EXAM", label(exam) + " is listed more than once.", id);
            }
            StartAssignment assignment = given.getFirst();
            if (assignment.part() != null && assignment.part() != 1) {
                error("UNKNOWN_OR_REPEATED_EXAM", label(exam) + " is not split, so it has no part "
                        + assignment.part() + ".", id);
                return;
            }
            Window window = fit(exam, assignment.startTimeslotId());
            if (window != null) {
                placed.put(id, List.of(new Part(exam, null, exam.studentCount(), window, assignment)));
            }
        }

        private void placeSplit(Exam exam, List<StartAssignment> given) {
            Long id = exam.requirementId();
            int[] seats = splitSeats(exam);
            Map<Integer, StartAssignment> byPart = new TreeMap<>();
            for (StartAssignment assignment : given) {
                int part = assignment.part() != null ? assignment.part() : (byPart.containsKey(1) ? 2 : 1);
                if ((part != 1 && part != 2) || byPart.putIfAbsent(part, assignment) != null) {
                    error("UNKNOWN_OR_REPEATED_EXAM", label(exam) + " part " + part + " is unknown or repeated.", id);
                }
            }
            StartAssignment first = byPart.get(1);
            if (first == null) {
                error("MISSING_EXAM", label(exam) + " has no time for its first (morning) part.", id);
                return;
            }
            Window morning = fit(exam, first.startTimeslotId());
            if (morning == null) {
                return;
            }
            List<Integer> daySessions = sessions.onDate(morning.day());
            if (daySessions.size() < 2 || morning.session() != daySessions.get(0)) {
                error("DRAWING_SESSION", label(exam) + " has " + exam.studentCount() + " students but its "
                        + typeName(exam) + " venues seat " + seats[0] + ", so it is split: part 1 in the first"
                        + " session and part 2 in the second session of one day. Choose a morning start on a day"
                        + " with two sessions.", id);
                return;
            }
            // A split exam moved with one start gets its second part in the next session of that day.
            StartAssignment second = byPart.getOrDefault(2,
                    new StartAssignment(id, sessions.firstSlot(daySessions.get(1)), null, 2, null));
            Window evening = fit(exam, second.startTimeslotId());
            if (evening == null) {
                return;
            }
            if (evening.session() != daySessions.get(1)) {
                error("DRAWING_SESSION", label(exam) + " part 2 must be in the second session of "
                        + morning.day() + ", the day of part 1.", id);
                return;
            }
            placed.put(id, List.of(
                    new Part(exam, 1, seats[0], morning, first),
                    new Part(exam, 2, seats[1], evening, second)));
        }

        /** The consecutive slots of one session from the start, or null (with an error) if the exam does not fit. */
        private Window fit(Exam exam, Long startSlotId) {
            Window window = sessions.window(startSlotId, exam.durationMinutes());
            if (window == null) {
                error("EXAM_DOES_NOT_FIT", label(exam) + " needs " + exam.durationMinutes()
                        + " uninterrupted minutes inside one exam session at the selected start."
                        + " Choose another start in this period.", exam.requirementId());
            }
            return window;
        }

        /** Seats of part 1 and part 2 when the exam must be split (H4), else null. Same rule as the solver. */
        private int[] splitSeats(Exam exam) {
            if (exam.requiredVenueType() != VenueType.DRAWING_OFFICE) {
                return null;
            }
            Set<Long> typed = typedVenues.get(exam.requirementId());
            if (typed == null) {
                return null;
            }
            int capacity = typed.stream().map(venues::get).filter(Objects::nonNull)
                    .mapToInt(Venue::examCapacity).sum();
            return capacity < exam.studentCount() ? new int[] {capacity, exam.studentCount() - capacity} : null;
        }

        // ---------- H6-H8: student conflicts ----------

        private void checkConflicts() {
            for (ConflictPair pair : input.conflictPairs()) {
                var first = placed.get(pair.firstRequirementId());
                var second = placed.get(pair.secondRequirementId());
                if (first == null || second == null) {
                    continue;
                }
                Exam a = exams.get(pair.firstRequirementId());
                Exam b = exams.get(pair.secondRequirementId());
                String both = label(a) + " and " + label(b);
                Long[] ids = {a.requirementId(), b.requirementId()};
                LocalDate dayA = first.getFirst().window().day();
                LocalDate dayB = second.getFirst().window().day();
                boolean sameDay = dayA.equals(dayB);
                if (pair.conflictType() == ConflictType.DIFFERENT_DAY) {
                    if (sameDay) {
                        error("PROPER_SAME_DAY", both + " share students who take both as proper modules,"
                                + " so they must be on different days.", ids);
                    } else if (Math.abs(ChronoUnit.DAYS.between(dayA, dayB)) == 1) {
                        warning("ADJACENT_DAYS", both + " share proper students and are on consecutive days."
                                + " Consider leaving a day between them.", ids);
                    }
                } else if (sameDay && (first.size() > 1 || second.size() > 1)) {
                    error("STUDENT_OR_GROUP_CLASH", both + " share a student, and a split drawing exam takes"
                            + " its whole day, so they must be on different days.", ids);
                } else if (first.stream().anyMatch(p -> second.stream()
                        .anyMatch(q -> p.window().session() == q.window().session()))) {
                    error("STUDENT_OR_GROUP_CLASH", both + " share a student and are in the same session.", ids);
                } else if (sameDay) {
                    warning("SAME_DAY_WORKLOAD", both + " share a student and are on the same day."
                            + " Consider spacing them out.", ids);
                }
                if (pair.firstHasProperStudents()) {
                    checkGap(a, dayA, b, dayB);
                }
                if (pair.secondHasProperStudents()) {
                    checkGap(b, dayB, a, dayA);
                }
            }
        }

        /** H8: `earlier` is not in the exam gap days of `later` (the gap days before `later`). */
        private void checkGap(Exam earlier, LocalDate earlierDay, Exam later, LocalDate laterDay) {
            int gap = later.examGapDays();
            long daysBefore = ChronoUnit.DAYS.between(earlierDay, laterDay);
            if (gap > 0 && daysBefore >= 1 && daysBefore <= gap) {
                error("EXAM_GAP", label(later) + " needs " + gap + " day(s) without " + label(earlier)
                        + " before it, but " + label(earlier) + " is only " + daysBefore + " day(s) earlier.",
                        earlier.requirementId(), later.requirementId());
            }
        }

        // ---------- H9: shared papers ----------

        private void checkSharedStarts() {
            for (var group : input.sharedExamGroups()) {
                Set<Long> starts = new LinkedHashSet<>();
                List<Long> members = new ArrayList<>();
                boolean split = false;
                for (Long id : group.requirementIds()) {
                    var parts = placed.get(id);
                    if (parts != null) {
                        // The last part: part 2 of a split exam, the whole exam otherwise.
                        starts.add(parts.getLast().window().slotIds().getFirst());
                        members.add(id);
                        split |= parts.size() > 1;
                    }
                }
                if (starts.size() > 1) {
                    error("SHARED_EXAM_START", "The shared paper " + members.stream().map(exams::get)
                                    .map(Check::label).toList() + (split
                                    ? " must start together with the afternoon part (part 2) of its split drawing exam."
                                    : " must start at the same time."),
                            members.toArray(Long[]::new));
                }
            }
        }

        // ---------- Venues ----------

        private List<ScheduledExam> seatExams() {
            // (venueId, timeslotId) -> students seated by all exams together
            Map<List<Long>, Integer> seated = new HashMap<>();
            // (venueId, timeslotId) -> exams in that venue and slot
            Map<List<Long>, Set<Long>> occupants = new HashMap<>();
            // (venueId, date) -> the typed exam that uses the venue that day (V-4)
            Map<List<Object>, Long> typedUse = new HashMap<>();

            // Given seats first, then given venues, then typed exams (few venues), then the biggest parts.
            List<Part> order = placed.values().stream().flatMap(List::stream)
                    .sorted(Comparator.<Part>comparingInt(part -> part.assignment().venues() != null ? 0 : 1)
                            .thenComparingInt(part -> part.assignment().venueIds() != null ? 0 : 1)
                            .thenComparingInt(part -> typedVenues.containsKey(part.exam().requirementId()) ? 0 : 1)
                            .thenComparing(Comparator.comparingInt(Part::students).reversed())
                            .thenComparing(part -> part.exam().requirementId()))
                    .toList();
            List<ScheduledExam> result = new ArrayList<>();
            for (Part part : order) {
                var seats = seatPart(part, seated, typedUse);
                if (seats == null) {
                    continue;
                }
                Long id = part.exam().requirementId();
                boolean typed = typedVenues.containsKey(id);
                for (var seat : seats) {
                    for (Long slotId : part.window().slotIds()) {
                        var key = List.of(seat.venueId(), slotId);
                        seated.merge(key, seat.allocatedCount(), Integer::sum);
                        occupants.computeIfAbsent(key, ignored -> new LinkedHashSet<>()).add(id);
                    }
                    if (typed) {
                        typedUse.put(List.of(seat.venueId(), part.window().day()), id);
                    }
                }
                result.add(scheduled(part, seats));
            }
            checkSharedCapacity(seated, occupants);
            checkTypedVenueDays(result, typedUse);
            return result.stream().sorted(Comparator.comparing(ScheduledExam::date)
                    .thenComparing(ScheduledExam::startTime).thenComparing(ScheduledExam::requirementId)
                    .thenComparing(exam -> exam.part() == null ? 0 : exam.part())).toList();
        }

        /** The seats of one part, or null (with an error) when it cannot be seated as given. */
        private List<VenueSeats> seatPart(Part part, Map<List<Long>, Integer> seated, Map<List<Object>, Long> typedUse) {
            Exam exam = part.exam();
            Long id = exam.requirementId();
            String what = label(exam) + (part.number() == null ? "" : " part " + part.number());
            Set<Long> allowed = typedVenues.get(id);
            StartAssignment assignment = part.assignment();

            if (assignment.venues() != null || assignment.venueIds() != null) {
                List<Long> requested = assignment.venues() != null
                        ? assignment.venues().stream().map(VenueSeats::venueId).toList()
                        : assignment.venueIds();
                if (requested.isEmpty() || requested.stream().anyMatch(Objects::isNull)
                        || new HashSet<>(requested).size() != requested.size()) {
                    error("INVALID_VENUE_SELECTION", what + " needs a list of distinct venue IDs.", id);
                    return null;
                }
                for (Long venueId : requested) {
                    Venue venue = venues.get(venueId);
                    if (venue == null) {
                        error("VENUES_UNAVAILABLE", what + " uses venue " + venueId
                                + ", which is unknown or not available for exams.", id);
                        return null;
                    }
                    if (allowed != null && !allowed.contains(venueId)) {
                        error("REQUIRED_VENUE_TYPE", what + " must use " + typeName(exam) + " venues, not "
                                + venue.venueName() + ".", id);
                        return null;
                    }
                    if (!isFree(venue, part.window())) {
                        error("VENUES_UNAVAILABLE", what + " uses " + venue.venueName()
                                + ", which is blocked or booked on " + part.window().day() + " at "
                                + part.window().start() + ".", id);
                        return null;
                    }
                }
                if (assignment.venues() != null) {
                    int total = assignment.venues().stream().mapToInt(VenueSeats::allocatedCount).sum();
                    if (assignment.venues().stream().anyMatch(seat -> seat.allocatedCount() <= 0)
                            || total != part.students()) {
                        error("INSUFFICIENT_VENUE_CAPACITY", what + " has " + part.students()
                                + " students but its venues seat " + total + " of them.", id);
                        return null;
                    }
                    return withGroups(part, assignment.venues());
                }
                // Venues without seat counts: share the students out over their free seats.
                var chosen = requested.stream().map(venues::get).toList();
                var seats = fill(chosen, part, seated);
                if (seats == null) {
                    int free = chosen.stream().mapToInt(venue -> freeSeats(venue, part.window(), seated)).sum();
                    error("INSUFFICIENT_VENUE_CAPACITY", what + " needs " + part.students()
                            + " seats, but the selected venues have " + free + " free seats at that time.", id);
                }
                return seats;
            }

            // No venues given: choose them as the solver may (allowed, free, V-4, best priority first).
            var candidates = venues.values().stream()
                    .filter(venue -> allowed == null || allowed.contains(venue.venueId()))
                    .filter(venue -> isFree(venue, part.window()))
                    .filter(venue -> allowed != null
                            || !typedUse.containsKey(List.of(venue.venueId(), part.window().day())))
                    .sorted(FILL_ORDER)
                    .toList();
            var seats = fill(candidates, part, seated);
            if (seats == null) {
                int free = candidates.stream().mapToInt(venue -> freeSeats(venue, part.window(), seated)).sum();
                error("VENUES_UNAVAILABLE", what + " needs " + part.students() + " seats on " + part.window().day()
                        + " at " + part.window().start() + ", but only " + free
                        + " suitable seats are free then. Choose another time.", id);
            }
            return seats;
        }

        /** Fills the venues in order with the part's students, or returns null when they do not fit. */
        private List<VenueSeats> fill(List<Venue> order, Part part, Map<List<Long>, Integer> seated) {
            int left = part.students();
            List<VenueSeats> seats = new ArrayList<>();
            for (Venue venue : order) {
                if (left == 0) {
                    break;
                }
                int take = Math.min(left, freeSeats(venue, part.window(), seated));
                if (take > 0) {
                    seats.add(new VenueSeats(venue.venueId(), take, null));
                    left -= take;
                }
            }
            return left == 0 ? withGroups(part, seats) : null;
        }

        /** Adds group seats where they are missing: the part's share of each group, in venue order. */
        private List<VenueSeats> withGroups(Part part, List<VenueSeats> seats) {
            if (seats.stream().allMatch(seat -> seat.groups() != null)) {
                return seats;
            }
            // Part 1 takes the first students of the groups, part 2 the rest.
            int skip = part.number() != null && part.number() == 2 ? part.exam().studentCount() - part.students() : 0;
            List<Group> examGroups = part.exam().groups();
            List<int[]> shares = new ArrayList<>(); // {index into examGroups, students}
            int need = part.students();
            for (int i = 0; i < examGroups.size() && need > 0; i++) {
                int size = examGroups.get(i).studentCount();
                int skipped = Math.min(skip, size);
                skip -= skipped;
                int take = Math.min(need, size - skipped);
                if (take > 0) {
                    shares.add(new int[] {i, take});
                    need -= take;
                }
            }
            List<VenueSeats> result = new ArrayList<>();
            int next = 0;
            for (VenueSeats seat : seats) {
                int room = seat.allocatedCount();
                List<GroupSeats> inVenue = new ArrayList<>();
                while (room > 0 && next < shares.size()) {
                    int[] share = shares.get(next);
                    int take = Math.min(room, share[1]);
                    inVenue.add(new GroupSeats(examGroups.get(share[0]).groupId(), take));
                    room -= take;
                    share[1] -= take;
                    if (share[1] == 0) {
                        next++;
                    }
                }
                result.add(new VenueSeats(seat.venueId(), seat.allocatedCount(), List.copyOf(inVenue)));
            }
            return result;
        }

        private void checkSharedCapacity(Map<List<Long>, Integer> seated, Map<List<Long>, Set<Long>> occupants) {
            Set<String> reported = new HashSet<>();
            for (var entry : seated.entrySet()) {
                Venue venue = venues.get(entry.getKey().get(0));
                if (venue == null || entry.getValue() <= venue.examCapacity()) {
                    continue;
                }
                var ids = occupants.get(entry.getKey());
                if (reported.add(venue.venueId() + ":" + ids)) {
                    error("VENUE_OVER_CAPACITY", venue.venueName() + " seats " + venue.examCapacity() + " but "
                            + entry.getValue() + " students of " + ids.stream().map(exams::get).map(Check::label).toList()
                            + " are placed in it at the same time.", ids.toArray(Long[]::new));
                }
            }
        }

        /** V-4: on the day a typed exam uses its venues, exams without a type do not use them. */
        private void checkTypedVenueDays(List<ScheduledExam> scheduled, Map<List<Object>, Long> typedUse) {
            for (ScheduledExam exam : scheduled) {
                if (typedVenues.containsKey(exam.requirementId())) {
                    continue;
                }
                for (RoomAllocation room : exam.venues()) {
                    Long owner = typedUse.get(List.of(room.venueId(), LocalDate.parse(exam.date())));
                    if (owner != null) {
                        error("TYPED_VENUE_DAY", label(exams.get(exam.requirementId())) + " uses " + room.venueName()
                                + " on " + exam.date() + ", which is kept for " + label(exams.get(owner))
                                + " that day.", exam.requirementId(), owner);
                    }
                }
            }
        }

        private ScheduledExam scheduled(Part part, List<VenueSeats> seats) {
            Exam exam = part.exam();
            Window window = part.window();
            List<RoomAllocation> rooms = new ArrayList<>();
            for (int i = 0; i < seats.size(); i++) {
                VenueSeats seat = seats.get(i);
                Venue venue = venues.get(seat.venueId());
                rooms.add(new RoomAllocation(venue.venueId(), venue.venueName(), roomLabel(i), venue.examCapacity(),
                        seat.allocatedCount(), seat.groups() == null ? List.of() : seat.groups().stream()
                                .map(group -> new GroupAllocation(group.groupId(), group.allocatedCount())).toList()));
            }
            return new ScheduledExam(exam.requirementId(), exam.moduleCode(), exam.moduleName(), exam.curriculum(),
                    exam.durationMinutes(), part.students(), window.day().toString(), window.start().toString(),
                    window.end().toString(), window.slotIds(), List.copyOf(rooms), part.number());
        }

        private static boolean isFree(Venue venue, Window window) {
            return window.slotIds().stream().noneMatch(venue.unavailableTimeslotIds()::contains);
        }

        private static int freeSeats(Venue venue, Window window, Map<List<Long>, Integer> seated) {
            int used = window.slotIds().stream()
                    .mapToInt(slotId -> seated.getOrDefault(List.of(venue.venueId(), slotId), 0)).max().orElse(0);
            return Math.max(0, venue.examCapacity() - used);
        }

        private static String roomLabel(int index) {
            return index >= 52 ? "Room " + (index + 1) : (char) ('A' + index / 2) + (index % 2 == 0 ? "-I" : "-II");
        }

        private static String typeName(Exam exam) {
            return exam.requiredVenueType().name().replace('_', ' ').toLowerCase();
        }

        private static String label(Exam exam) {
            return exam.moduleCode() + " " + exam.moduleName() + " (" + exam.curriculum() + ")";
        }

        private void error(String code, String description, Long... ids) {
            issues.add(new Issue("ERROR", code, description, List.of(ids)));
        }

        private void warning(String code, String description, Long... ids) {
            issues.add(new Issue("WARNING", code, description, List.of(ids)));
        }
    }

    /** One placed exam part: number is null for a whole exam, 1 or 2 for a split drawing exam. */
    private record Part(Exam exam, Integer number, int students, Window window, StartAssignment assignment) {}

    private record Window(LocalDate day, LocalTime start, LocalTime end, int session, List<Long> slotIds) {}

    /** The exam sessions: runs of slots on one day where each slot starts when the previous one ends. */
    private static final class Sessions {

        private final List<Slot> slots;
        private final Map<Long, Integer> indexOf = new HashMap<>();
        private final List<Integer> sessionOf = new ArrayList<>();
        private final List<Integer> sessionStart = new ArrayList<>();
        private final Map<LocalDate, List<Integer>> byDate = new HashMap<>();

        Sessions(List<Slot> input) {
            slots = input.stream()
                    .sorted(Comparator.comparing(Slot::date).thenComparing(Slot::startTime)).toList();
            for (int i = 0; i < slots.size(); i++) {
                Slot slot = slots.get(i);
                indexOf.put(slot.timeslotId(), i);
                Slot previous = i == 0 ? null : slots.get(i - 1);
                if (previous == null || !previous.date().equals(slot.date())
                        || !LocalTime.parse(previous.endTime()).equals(LocalTime.parse(slot.startTime()))) {
                    sessionStart.add(i);
                    byDate.computeIfAbsent(LocalDate.parse(slot.date()), ignored -> new ArrayList<>())
                            .add(sessionStart.size() - 1);
                }
                sessionOf.add(sessionStart.size() - 1);
            }
        }

        List<Integer> onDate(LocalDate date) {
            return byDate.getOrDefault(date, List.of());
        }

        Long firstSlot(int session) {
            return slots.get(sessionStart.get(session)).timeslotId();
        }

        Window window(Long startSlotId, int minutes) {
            Integer index = indexOf.get(startSlotId);
            if (index == null || minutes <= 0) {
                return null;
            }
            int session = sessionOf.get(index);
            Slot first = slots.get(index);
            LocalTime start = LocalTime.parse(first.startTime());
            List<Long> ids = new ArrayList<>();
            for (int i = index; i < slots.size() && sessionOf.get(i) == session; i++) {
                ids.add(slots.get(i).timeslotId());
                long length = Duration.between(start, LocalTime.parse(slots.get(i).endTime())).toMinutes();
                // A duration that is not a whole number of slots (e.g. 45 minutes) books the next whole slot,
                // as the solver does (slot_count rounds up).
                if (length >= minutes) {
                    return new Window(LocalDate.parse(first.date()), start,
                            LocalTime.parse(slots.get(i).endTime()), session, List.copyOf(ids));
                }
            }
            return null;
        }
    }
}
