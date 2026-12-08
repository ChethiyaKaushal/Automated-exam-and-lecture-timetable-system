package com.university.exam_lecture_timetable.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.entity.HolidaySource;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class ExamTimeslotServiceTests {

    // 2026-12-04 Friday, 05 Saturday, 06 Sunday, 07 Monday, 08 Tuesday.
    private static final LocalDate FRIDAY = LocalDate.of(2026, 12, 4);
    private static final LocalDate SATURDAY = LocalDate.of(2026, 12, 5);
    private static final LocalDate MONDAY = LocalDate.of(2026, 12, 7);
    private static final LocalDate TUESDAY = LocalDate.of(2026, 12, 8);

    private final TimeslotRepository timeslots = mock(TimeslotRepository.class);
    private final HolidayRepository holidays = mock(HolidayRepository.class);
    private final TimeslotGridService grid = mock(TimeslotGridService.class);
    private final HolidayService holidayService = mock(HolidayService.class);
    private ExamTimeslotService service;
    private CalendarPeriodEntity period;

    @BeforeEach
    void setUp() {
        service = new ExamTimeslotService(timeslots, holidays, holidayService, grid);
        period = new CalendarPeriodEntity();
        period.setStartingDate(FRIDAY);
        period.setEndDate(TUESDAY);
        // Full 06:00-21:00 grid for the five days.
        List<TimeslotEntity> all = new ArrayList<>();
        long id = 1;
        for (LocalDate d = FRIDAY; !d.isAfter(TUESDAY); d = d.plusDays(1)) {
            for (LocalTime t = LocalTime.of(6, 0); t.isBefore(LocalTime.of(21, 0)); t = t.plusMinutes(30)) {
                var slot = new TimeslotEntity();
                slot.setTimeslotId(id++);
                slot.setDate(d);
                slot.setStartTime(t);
                slot.setEndTime(t.plusMinutes(30));
                all.add(slot);
            }
        }
        when(timeslots.findByDateBetweenOrderByDateAscStartTimeAsc(FRIDAY, TUESDAY)).thenReturn(all);
        when(holidays.findByDateBetween(any(), any())).thenReturn(List.of());
    }

    @Test
    void keepsOnlyTheTwoExamSessionsFromMondayToSaturday() {
        var slots = service.examSlots(period);

        // Friday, Saturday, Monday, Tuesday (Sunday is off) -> 4 days x (6 + 9) slots.
        assertEquals(60, slots.size());
        assertEquals(List.of(FRIDAY, SATURDAY, MONDAY, TUESDAY),
                slots.stream().map(TimeslotEntity::getDate).distinct().toList());
        var monday = slots.stream().filter(s -> s.getDate().equals(MONDAY)).toList();
        assertEquals(LocalTime.of(9, 0), monday.getFirst().getStartTime());
        assertEquals(LocalTime.of(11, 30), monday.get(5).getStartTime());
        assertEquals(LocalTime.of(13, 30), monday.get(6).getStartTime());
        assertEquals(LocalTime.of(18, 0), monday.getLast().getEndTime());
    }

    @Test
    void holidayTableDatesAreSkipped() {
        when(holidays.findByDateBetween(FRIDAY, TUESDAY)).thenReturn(List.of(
                new HolidayEntity(MONDAY, "Poya", HolidaySource.IMPORTED),
                new HolidayEntity(TUESDAY, "Faculty day", HolidaySource.MANUAL)));

        var dates = service.examSlots(period).stream().map(TimeslotEntity::getDate).distinct().toList();

        assertEquals(List.of(FRIDAY, SATURDAY), dates);
    }

    @Test
    void creatingAPeriodSavesItsHolidaysAndFillsTheGrid() {
        service.createFor(period, List.of(MONDAY));

        verify(holidayService).saveManual(List.of(MONDAY));
        verify(grid).createGrid(FRIDAY, TUESDAY);
    }

    @Test
    void monthWithoutImportedHolidayIsReported() {
        var crossing = new CalendarPeriodEntity();
        crossing.setStartingDate(LocalDate.of(2026, 12, 20));
        crossing.setEndDate(LocalDate.of(2027, 1, 10));
        when(holidays.findByDateBetween(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 31)))
                .thenReturn(List.of(new HolidayEntity(LocalDate.of(2026, 12, 23), "Poya", HolidaySource.IMPORTED)));
        when(holidays.findByDateBetween(LocalDate.of(2027, 1, 1), LocalDate.of(2027, 1, 31)))
                .thenReturn(List.of(new HolidayEntity(LocalDate.of(2027, 1, 5), "Faculty day", HolidaySource.MANUAL)));

        assertEquals(List.of(java.time.YearMonth.of(2027, 1)), service.monthsWithoutImportedHolidays(crossing));
    }

    @Test
    void periodWithOnlyASundayIsRejected() {
        var weekend = new CalendarPeriodEntity();
        weekend.setStartingDate(LocalDate.of(2026, 12, 6));
        weekend.setEndDate(LocalDate.of(2026, 12, 6));

        assertThrows(BadRequestException.class, () -> service.createFor(weekend, List.of()));
    }
}
