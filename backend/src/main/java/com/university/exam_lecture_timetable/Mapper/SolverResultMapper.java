package com.university.exam_lecture_timetable.Mapper;

import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.request.StartAssignment.GroupSeats;
import com.university.exam_lecture_timetable.dto.request.StartAssignment.VenueSeats;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.GroupAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.RoomAllocation;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableDraft.ScheduledExam;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput.Assignment;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * A solver result that is not saved yet -> what the Result tab shows and edits.
 * <ul>
 *   <li>{@link #assignments}: the exam parts with their exact seats per venue and group, in the form the
 *       review and "Save as Draft" (POST /drafts) take, so an unedited result is saved as the solver made it.</li>
 *   <li>{@link #scheduledExams}: the table rows, with module and venue details from the solver input.</li>
 * </ul>
 * part is 1 or 2 for a split drawing exam and null for a whole exam.
 */
public final class SolverResultMapper {

    private static final Comparator<Assignment> ORDER = Comparator.comparing(Assignment::date)
            .thenComparing(Assignment::startTime).thenComparing(Assignment::requirementId)
            .thenComparing(Assignment::partNumber);

    private SolverResultMapper() {}

    public static List<StartAssignment> assignments(SolverOutput output) {
        Map<Long, Integer> parts = partCount(output);
        return sorted(output).stream().map(part -> new StartAssignment(
                part.requirementId(), part.startTimeslotId(), null,
                parts.get(part.requirementId()) > 1 ? part.partNumber() : null,
                nullToEmpty(part.venues()).stream().map(venue -> new VenueSeats(venue.venueId(), venue.allocatedCount(),
                        nullToEmpty(venue.groups()).stream()
                                .map(group -> new GroupSeats(group.groupId(), group.allocatedCount())).toList()))
                        .toList())).toList();
    }

    public static List<ScheduledExam> scheduledExams(SolverInput input, SolverOutput output) {
        Map<Long, SolverInput.Exam> exams = new HashMap<>();
        input.exams().forEach(exam -> exams.put(exam.requirementId(), exam));
        Map<Long, SolverInput.Venue> venues = new HashMap<>();
        input.venues().forEach(venue -> venues.put(venue.venueId(), venue));
        Map<Long, Integer> parts = partCount(output);

        List<ScheduledExam> rows = new ArrayList<>();
        for (Assignment part : sorted(output)) {
            SolverInput.Exam exam = exams.get(part.requirementId());
            if (exam == null) {
                continue; // not an exam of this period: the database check reports it
            }
            List<RoomAllocation> rooms = new ArrayList<>();
            var seats = nullToEmpty(part.venues());
            for (int i = 0; i < seats.size(); i++) {
                var seat = seats.get(i);
                SolverInput.Venue venue = venues.get(seat.venueId());
                rooms.add(new RoomAllocation(seat.venueId(), venue == null ? "Venue " + seat.venueId() : venue.venueName(),
                        roomLabel(i), venue == null ? 0 : venue.examCapacity(), seat.allocatedCount(),
                        nullToEmpty(seat.groups()).stream()
                                .map(group -> new GroupAllocation(group.groupId(), group.allocatedCount())).toList()));
            }
            rows.add(new ScheduledExam(part.requirementId(), exam.moduleCode(), exam.moduleName(), exam.curriculum(),
                    exam.durationMinutes(), part.studentCount(), part.date(), shortTime(part.startTime()),
                    shortTime(part.endTime()), nullToEmpty(part.timeslotIds()), List.copyOf(rooms),
                    parts.get(part.requirementId()) > 1 ? part.partNumber() : null));
        }
        return rows;
    }

    private static List<Assignment> sorted(SolverOutput output) {
        return nullToEmpty(output.assignments()).stream().sorted(ORDER).toList();
    }

    private static Map<Long, Integer> partCount(SolverOutput output) {
        Map<Long, Integer> parts = new HashMap<>();
        nullToEmpty(output.assignments()).forEach(part -> parts.merge(part.requirementId(), 1, Integer::sum));
        return parts;
    }

    /** "09:00:00" -> "09:00", as the saved timetable shows times. */
    private static String shortTime(String time) {
        return time != null && time.length() > 5 ? time.substring(0, 5) : time;
    }

    private static String roomLabel(int index) {
        return index >= 52 ? "Room " + (index + 1) : (char) ('A' + index / 2) + (index % 2 == 0 ? "-I" : "-II");
    }

    private static <T> List<T> nullToEmpty(List<T> list) {
        return list == null ? List.of() : list;
    }
}
