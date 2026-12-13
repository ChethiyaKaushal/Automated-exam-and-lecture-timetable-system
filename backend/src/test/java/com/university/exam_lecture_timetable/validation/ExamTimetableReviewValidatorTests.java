package com.university.exam_lecture_timetable.validation;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.request.StartAssignment.VenueSeats;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.ScheduledExam;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Issue;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Review;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.ConflictPair;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.ConflictType;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Exam;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.FixedAssignment;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Group;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.SharedExamGroup;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Slot;
import com.university.exam_lecture_timetable.dto.solver.SolverInput.Venue;
import com.university.exam_lecture_timetable.entity.VenueType;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** The review uses the solver's hard rules (H1-H9, shared venue capacity, typed venues, V-4). */
class ExamTimetableReviewValidatorTests {

    // Day d (0, 1, 2, ...) has a morning session 09:00-12:00 and an afternoon session 13:30-16:30,
    // six 30-minute slots each. Slot id = 100 * (d + 1) + index (index 0-5 morning, 6-11 afternoon).
    private static final LocalDate FIRST_DAY = LocalDate.of(2027, 1, 4);
    private static final Venue HALL_A = new Venue(10L, "Hall A", VenueType.LECTURE_HALL, 100, 1, List.of());
    private static final Venue HALL_B = new Venue(11L, "Hall B", VenueType.LECTURE_HALL, 60, 2, List.of());
    private static final Venue DO1 = new Venue(20L, "DO1", VenueType.DRAWING_OFFICE, 145, 1, List.of());
    private static final Venue DO2 = new Venue(21L, "DO2", VenueType.DRAWING_OFFICE, 145, 1, List.of());

    private static long morning(int day) {
        return 100L * (day + 1);
    }

    private static long afternoon(int day) {
        return 100L * (day + 1) + 6;
    }

    private static List<Slot> slots(int days) {
        List<Slot> slots = new ArrayList<>();
        for (int d = 0; d < days; d++) {
            String date = FIRST_DAY.plusDays(d).toString();
            for (int i = 0; i < 12; i++) {
                LocalTime start = (i < 6 ? LocalTime.of(9, 0) : LocalTime.of(13, 30)).plusMinutes(30L * (i % 6));
                slots.add(new Slot(100L * (d + 1) + i, date, start.toString(), start.plusMinutes(30).toString()));
            }
        }
        return slots;
    }

    private static Exam exam(long id, int students) {
        return exam(id, students, null, 0);
    }

    private static Exam exam(long id, int students, VenueType type, int gapDays) {
        return new Exam(id, id, "M" + id, "Module " + id, "C-23", 1L, 1L, 180, gapDays, type, students,
                List.of(new Group(1000 + id, students)));
    }

    private static SolverInput input(List<Exam> exams, List<Venue> venues, List<ConflictPair> pairs) {
        return input(exams, venues, pairs, List.of());
    }

    private static SolverInput input(List<Exam> exams, List<Venue> venues, List<ConflictPair> pairs,
                                     List<SharedExamGroup> shared) {
        List<FixedAssignment> fixed = exams.stream().filter(exam -> exam.requiredVenueType() != null)
                .map(exam -> new FixedAssignment(exam.requirementId(), venues.stream()
                        .filter(venue -> venue.venueType() == exam.requiredVenueType()).map(Venue::venueId).toList()))
                .toList();
        return new SolverInput(1L, exams, slots(4), venues, pairs, shared, fixed);
    }

    private static StartAssignment at(long requirementId, long slotId) {
        return new StartAssignment(requirementId, slotId);
    }

    private static List<String> errors(Review review) {
        return review.issues().stream().filter(issue -> "ERROR".equals(issue.severity())).map(Issue::code).toList();
    }

    private static List<String> warnings(Review review) {
        return review.issues().stream().filter(issue -> "WARNING".equals(issue.severity())).map(Issue::code).toList();
    }

    @Test
    void examsShareAVenueUpToItsCapacityPerSlot() {
        var input = input(List.of(exam(1, 40), exam(2, 50)), List.of(HALL_A), List.of());

        Review review = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(0))));

        assertTrue(review.valid(), review.issues().toString());
        assertEquals(2, review.exams().size());
        assertTrue(review.exams().stream().allMatch(exam -> exam.venues().size() == 1
                && exam.venues().getFirst().venueId().equals(HALL_A.venueId())
                && exam.venues().getFirst().allocatedCount() == exam.studentCount()));
    }

    @Test
    void givenSeatsOverAVenueCapacityAreRejected() {
        var input = input(List.of(exam(1, 70), exam(2, 50)), List.of(HALL_A, HALL_B), List.of());
        var first = new StartAssignment(1L, morning(0), null, null, List.of(new VenueSeats(10L, 70, null)));
        var second = new StartAssignment(2L, morning(0), null, null, List.of(new VenueSeats(10L, 50, null)));

        Review review = ExamTimetableReviewValidator.review(input, List.of(first, second));

        assertEquals(List.of("VENUE_OVER_CAPACITY"), errors(review));
    }

    @Test
    void anExamWithoutRoomMovesToFreeSeatsOrIsRejected() {
        var input = input(List.of(exam(1, 90), exam(2, 60)), List.of(HALL_A, HALL_B), List.of());
        assertTrue(ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(0)))).valid());

        var crowded = input(List.of(exam(1, 90), exam(2, 80)), List.of(HALL_A, HALL_B), List.of());
        Review review = ExamTimetableReviewValidator.review(crowded, List.of(at(1, morning(0)), at(2, morning(0))));
        assertEquals(List.of("VENUES_UNAVAILABLE"), errors(review));
    }

    @Test
    void repeatStudentsMayNotShareASessionButMayShareADay() {
        var pair = List.of(new ConflictPair(1L, 2L, ConflictType.NO_TIME_OVERLAP, true, false));
        var input = input(List.of(exam(1, 40), exam(2, 30)), List.of(HALL_A, HALL_B), pair);

        Review sameSession = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(0))));
        assertEquals(List.of("STUDENT_OR_GROUP_CLASH"), errors(sameSession));

        Review sameDay = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, afternoon(0))));
        assertTrue(sameDay.valid(), sameDay.issues().toString());
        assertEquals(List.of("SAME_DAY_WORKLOAD"), warnings(sameDay));
    }

    @Test
    void properStudentsNeedDifferentDays() {
        var pair = List.of(new ConflictPair(1L, 2L, ConflictType.DIFFERENT_DAY, true, true));
        var input = input(List.of(exam(1, 40), exam(2, 30)), List.of(HALL_A, HALL_B), pair);

        Review sameDay = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, afternoon(0))));
        assertEquals(List.of("PROPER_SAME_DAY"), errors(sameDay));

        Review nextDay = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(1))));
        assertTrue(nextDay.valid());
        assertEquals(List.of("ADJACENT_DAYS"), warnings(nextDay));

        Review spaced = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(2))));
        assertTrue(spaced.valid());
        assertTrue(spaced.issues().isEmpty());
    }

    @Test
    void gapDaysApplyBeforeAnExamForItsProperStudents() {
        var pair = List.of(new ConflictPair(1L, 2L, ConflictType.NO_TIME_OVERLAP, true, false));
        var input = input(List.of(exam(1, 40), exam(2, 30, null, 2)), List.of(HALL_A, HALL_B), pair);

        Review tooClose = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(2))));
        assertEquals(List.of("EXAM_GAP"), errors(tooClose));

        Review enough = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(3))));
        assertTrue(enough.valid(), enough.issues().toString());

        // Only the side with proper students: exam 2 first is fine.
        Review reversed = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(1)), at(2, morning(0))));
        assertTrue(reversed.valid(), reversed.issues().toString());
    }

    @Test
    void aDrawingExamLargerThanItsOfficesIsSplitOverOneDay() {
        var drawing = exam(3, 400, VenueType.DRAWING_OFFICE, 0);
        var input = input(List.of(drawing), List.of(HALL_A, DO1, DO2), List.of());

        Review review = ExamTimetableReviewValidator.review(input, List.of(at(3, morning(0))));

        assertTrue(review.valid(), review.issues().toString());
        assertEquals(2, review.exams().size());
        ScheduledExam first = review.exams().get(0);
        ScheduledExam second = review.exams().get(1);
        assertEquals(1, first.part());
        assertEquals(290, first.studentCount());
        assertEquals(2, second.part());
        assertEquals(110, second.studentCount());
        assertEquals(first.date(), second.date());
        assertEquals("13:30", second.startTime());
        assertTrue(review.exams().stream().flatMap(exam -> exam.venues().stream())
                .allMatch(venue -> venue.venueId() == 20L || venue.venueId() == 21L));

        Review afternoonStart = ExamTimetableReviewValidator.review(input, List.of(at(3, afternoon(0))));
        assertEquals(List.of("DRAWING_SESSION"), errors(afternoonStart));
    }

    @Test
    void aSplitExamTakesItsWholeDayForRepeatStudents() {
        var drawing = exam(3, 400, VenueType.DRAWING_OFFICE, 0);
        var pair = List.of(new ConflictPair(1L, 3L, ConflictType.NO_TIME_OVERLAP, false, true));
        var input = input(List.of(exam(1, 40), drawing), List.of(HALL_A, DO1, DO2), pair);

        Review review = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(3, morning(0))));
        assertTrue(errors(review).contains("STUDENT_OR_GROUP_CLASH"));

        Review otherDay = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(1)), at(3, morning(0))));
        assertTrue(otherDay.valid(), otherDay.issues().toString());
    }

    @Test
    void typedExamsUseTheirTypeAndKeepThoseVenuesForTheDay() {
        var drawing = exam(3, 100, VenueType.DRAWING_OFFICE, 0);
        var input = input(List.of(exam(1, 40), drawing), List.of(HALL_A, DO1, DO2), List.of());

        Review wrongType = ExamTimetableReviewValidator.review(input,
                List.of(at(1, morning(1)), new StartAssignment(3L, morning(0), List.of(10L))));
        assertEquals(List.of("REQUIRED_VENUE_TYPE"), errors(wrongType));

        Review sameDayOffice = ExamTimetableReviewValidator.review(input,
                List.of(new StartAssignment(1L, afternoon(0), List.of(DO1.venueId())), at(3, morning(0))));
        assertTrue(errors(sameDayOffice).contains("TYPED_VENUE_DAY"), sameDayOffice.issues().toString());
    }

    @Test
    void sharedPapersStartTogether() {
        var input = input(List.of(exam(1, 40), exam(2, 30)), List.of(HALL_A, HALL_B), List.of(),
                List.of(new SharedExamGroup(List.of(1L, 2L))));

        Review apart = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, afternoon(0))));
        assertEquals(List.of("SHARED_EXAM_START"), errors(apart));

        assertTrue(ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, morning(0)))).valid());
    }

    @Test
    void aSharedPaperStartsWithTheAfternoonPartOfItsSplitExam() {
        var big = exam(1, 546, VenueType.DRAWING_OFFICE, 0);
        var group = List.of(new SharedExamGroup(List.of(1L, 2L)));
        var input = input(List.of(big, exam(2, 34, VenueType.DRAWING_OFFICE, 0)), List.of(DO1, DO2), List.of(), group);

        Review together = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, afternoon(0))));
        assertTrue(together.valid(), together.issues().toString());

        Review otherDay = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0)), at(2, afternoon(1))));
        assertEquals(List.of("SHARED_EXAM_START"), errors(otherDay));

        // 256 + 35 students do not fit the 290 seats of the afternoon.
        var full = input(List.of(big, exam(2, 35, VenueType.DRAWING_OFFICE, 0)), List.of(DO1, DO2), List.of(), group);
        Review noRoom = ExamTimetableReviewValidator.review(full, List.of(at(1, morning(0)), at(2, afternoon(0))));
        assertEquals(List.of("VENUES_UNAVAILABLE"), errors(noRoom));
    }

    @Test
    void startsMustFitOneSessionAndEveryExamOnce() {
        var input = input(List.of(exam(1, 40), exam(2, 30)), List.of(HALL_A, HALL_B), List.of());

        Review late = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0) + 2), at(2, morning(1))));
        assertEquals(List.of("EXAM_DOES_NOT_FIT"), errors(late));

        // An exam the solver left unscheduled does not block editing the others: it is a warning.
        Review missing = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0))));
        assertTrue(missing.valid(), missing.issues().toString());
        assertEquals(List.of("MISSING_EXAM"), warnings(missing));

        Review repeated = ExamTimetableReviewValidator.review(input,
                List.of(at(1, morning(0)), at(1, morning(1)), at(2, morning(2)), at(99, morning(0))));
        assertEquals(List.of("UNKNOWN_OR_REPEATED_EXAM", "UNKNOWN_OR_REPEATED_EXAM"), errors(repeated));
    }

    @Test
    void aDurationBetweenSlotsBooksTheNextWholeSlot() {
        var short45 = new Exam(1L, 1L, "M1", "Module 1", "C-23", 1L, 1L, 45, 0, null, 40,
                List.of(new Group(1001L, 40)));
        var input = input(List.of(short45), List.of(HALL_A), List.of());

        Review review = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0))));

        assertTrue(review.valid(), review.issues().toString());
        assertEquals(List.of(morning(0), morning(0) + 1), review.exams().getFirst().timeslotIds());
        assertEquals("10:00", review.exams().getFirst().endTime());
    }

    @Test
    void anOpenedTimetableOnlyGetsTheCloseExamNotes() {
        var pairs = List.of(
                new ConflictPair(1L, 2L, ConflictType.NO_TIME_OVERLAP, true, false),
                new ConflictPair(1L, 3L, ConflictType.DIFFERENT_DAY, true, true));
        var input = input(List.of(exam(1, 40), exam(2, 30), exam(3, 20)), List.of(HALL_A, HALL_B), pairs);
        var exams = ExamTimetableReviewValidator.review(input,
                List.of(at(1, morning(0)), at(2, afternoon(0)), at(3, morning(1)))).exams();

        Review opened = ExamTimetableReviewValidator.closeExams(input, exams);

        assertTrue(opened.valid());
        assertEquals(exams, opened.exams(), "the saved rows are shown as they are");
        assertEquals(List.of("SAME_DAY_WORKLOAD", "ADJACENT_DAYS"), warnings(opened));
        assertTrue(errors(opened).isEmpty());
    }

    @Test
    void blockedOrBookedVenuesCannotBeUsed() {
        var blocked = new Venue(10L, "Hall A", VenueType.LECTURE_HALL, 100, 1, List.of(morning(0)));
        var input = input(List.of(exam(1, 40)), List.of(blocked, HALL_B), List.of());

        Review chosen = ExamTimetableReviewValidator.review(input, List.of(new StartAssignment(1L, morning(0), List.of(10L))));
        assertEquals(List.of("VENUES_UNAVAILABLE"), errors(chosen));

        Review automatic = ExamTimetableReviewValidator.review(input, List.of(at(1, morning(0))));
        assertTrue(automatic.valid());
        assertEquals(11L, automatic.exams().getFirst().venues().getFirst().venueId());
        assertFalse(automatic.exams().getFirst().venues().getFirst().groups().isEmpty());
    }
}
