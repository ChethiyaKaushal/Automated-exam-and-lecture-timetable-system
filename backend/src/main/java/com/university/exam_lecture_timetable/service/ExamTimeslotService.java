package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.HolidaySource;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Exam view of the shared time grid: which grid slots an exam period may use.
 * Exam slots are 09:00-12:00 and 13:30-18:00, Monday to Saturday (only Sunday is off), on days that
 * are not in the holiday table.
 */
@Service
public class ExamTimeslotService {

    static final LocalTime MORNING_START = LocalTime.of(9, 0);
    static final LocalTime MORNING_END = LocalTime.NOON;
    static final LocalTime AFTERNOON_START = LocalTime.of(13, 30);
    static final LocalTime AFTERNOON_END = LocalTime.of(18, 0);

    private final TimeslotRepository timeslots;
    private final HolidayRepository holidays;
    private final HolidayService holidayService;
    private final TimeslotGridService grid;

    public ExamTimeslotService(TimeslotRepository timeslots, HolidayRepository holidays,
                               HolidayService holidayService, TimeslotGridService grid) {
        this.timeslots = timeslots;
        this.holidays = holidays;
        this.holidayService = holidayService;
        this.grid = grid;
    }

    /**
     * Called when an exam period is created: saves the holidays from the period form (MANUAL),
     * makes sure the grid has slots for the whole period (also beyond the 6-month window), and
     * checks that at least one exam slot is left.
     */
    @Transactional
    void createFor(CalendarPeriodEntity period, List<LocalDate> holidayDates) {
        holidayService.saveManual(holidayDates);
        grid.createGrid(period.getStartingDate(), period.getEndDate());
        if (examSlots(period).isEmpty()) {
            throw new BadRequestException("Choose an exam period with at least one Monday-Saturday that is not a holiday.");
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

    /** Holiday dates inside the period (holiday table). */
    @Transactional(readOnly = true)
    public Set<LocalDate> holidayDates(CalendarPeriodEntity period) {
        Set<LocalDate> off = new HashSet<>();
        if (period.getStartingDate() != null && period.getEndDate() != null) {
            holidays.findByDateBetween(period.getStartingDate(), period.getEndDate())
                    .forEach(holiday -> off.add(holiday.getDate()));
        }
        return off;
    }

    /**
     * Calendar months touched by the period that have no IMPORTED holiday at all. Every month has a
     * Poya day, so such a month most likely means the public holidays were not loaded (no internet,
     * or the period is further ahead than the 6-month import window).
     */
    @Transactional(readOnly = true)
    public List<YearMonth> monthsWithoutImportedHolidays(CalendarPeriodEntity period) {
        if (period.getStartingDate() == null || period.getEndDate() == null) {
            return List.of();
        }
        List<YearMonth> missing = new ArrayList<>();
        for (YearMonth month = YearMonth.from(period.getStartingDate());
             !month.isAfter(YearMonth.from(period.getEndDate())); month = month.plusMonths(1)) {
            boolean loaded = holidays.findByDateBetween(month.atDay(1), month.atEndOfMonth()).stream()
                    .anyMatch(holiday -> holiday.getSource() == HolidaySource.IMPORTED);
            if (!loaded) {
                missing.add(month);
            }
        }
        return missing;
    }

    // Exams are held Monday to Saturday; only Sunday is off.
    static boolean isExamDay(LocalDate date) {
        return date.getDayOfWeek() != DayOfWeek.SUNDAY;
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
