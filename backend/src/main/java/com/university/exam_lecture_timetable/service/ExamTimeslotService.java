package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.entity.HolidaySource;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Collectors;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Exam view of the shared time grid: which grid slots an exam period may use.
 * Exam slots are 09:00-12:00 and 13:30-18:00 on weekdays that are not holidays
 * (holiday table + the timetable.exam.holiday-dates setting).
 */
@Service
public class ExamTimeslotService {

    static final LocalTime MORNING_START = LocalTime.of(9, 0);
    static final LocalTime MORNING_END = LocalTime.NOON;
    static final LocalTime AFTERNOON_START = LocalTime.of(13, 30);
    static final LocalTime AFTERNOON_END = LocalTime.of(18, 0);

    private final TimeslotRepository timeslots;
    private final HolidayRepository holidays;
    private final TimeslotGridService grid;
    private final Set<LocalDate> configuredHolidays;

    // Parse configured holiday dates into an unmodifiable set for exam scheduling.
    public ExamTimeslotService(TimeslotRepository timeslots, HolidayRepository holidays, TimeslotGridService grid,
                               @Value("${timetable.exam.holiday-dates:}") String holidayDates) {
        this.timeslots = timeslots;
        this.holidays = holidays;
        this.grid = grid;
        this.configuredHolidays = Arrays.stream(holidayDates.split(","))
                .map(String::trim).filter(value -> !value.isEmpty()).map(LocalDate::parse)
                .collect(Collectors.toUnmodifiableSet());
    }

    /**
     * Called when an exam period is created: saves the holidays from the period form (MANUAL),
     * makes sure the grid has slots for the whole period (also beyond the 6-month window), and
     * checks that at least one exam slot is left.
     */
    @Transactional
    void createFor(CalendarPeriodEntity period, List<LocalDate> holidayDates) {
        saveHolidays(holidayDates);
        grid.createGrid(period.getStartingDate(), period.getEndDate());
        if (examSlots(period).isEmpty()) {
            throw new BadRequestException("Choose an exam period with at least one weekday that is not a holiday.");
        }
    }

    /** The grid slots an exam period may use, in time order. */
    @Transactional(readOnly = true)
    public List<TimeslotEntity> examSlots(CalendarPeriodEntity period) {
        LocalDate from = period.getStartingDate();
        LocalDate to = period.getEndDate();
        if (from == null || to == null || to.isBefore(from)) {
            return List.of();
        }
        Set<LocalDate> off = holidayDates(period);
        return timeslots.findByDateBetweenOrderByDateAscStartTimeAsc(from, to).stream()
                .filter(slot -> isExamDay(slot.getDate()) && !off.contains(slot.getDate()) && isExamTime(slot))
                .toList();
    }

    /** Holiday dates inside the period: holiday table + the holiday-dates setting. */
    @Transactional(readOnly = true)
    public Set<LocalDate> holidayDates(CalendarPeriodEntity period) {
        Set<LocalDate> off = new HashSet<>(configuredHolidays);
        if (period.getStartingDate() != null && period.getEndDate() != null) {
            holidays.findByDateBetween(period.getStartingDate(), period.getEndDate())
                    .forEach(holiday -> off.add(holiday.getDate()));
        }
        return off;
    }

    private void saveHolidays(List<LocalDate> holidayDates) {
        if (holidayDates == null || holidayDates.isEmpty()) {
            return;
        }
        TreeSet<LocalDate> dates = new TreeSet<>(holidayDates);
        holidays.findByDateBetween(dates.first(), dates.last())
                .forEach(existing -> dates.remove(existing.getDate()));
        holidays.saveAll(dates.stream().map(date -> new HolidayEntity(date, null, HolidaySource.MANUAL)).toList());
    }

    // Exams are held Monday to Friday.
    static boolean isExamDay(LocalDate date) {
        DayOfWeek day = date.getDayOfWeek();
        return day != DayOfWeek.SATURDAY && day != DayOfWeek.SUNDAY;
    }

    // The slot lies fully inside the morning or the afternoon exam session.
    static boolean isExamTime(TimeslotEntity slot) {
        LocalTime start = slot.getStartTime();
        LocalTime end = slot.getEndTime();
        if (start == null || end == null) {
            return false;
        }
        return (!start.isBefore(MORNING_START) && !end.isAfter(MORNING_END))
                || (!start.isBefore(AFTERNOON_START) && !end.isAfter(AFTERNOON_END));
    }
}
