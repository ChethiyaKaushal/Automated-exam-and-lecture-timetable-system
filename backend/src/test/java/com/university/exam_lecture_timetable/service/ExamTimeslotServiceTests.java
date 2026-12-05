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
import org.mockito.ArgumentCaptor;

class ExamTimeslotServiceTests {

    // 2026-12-04 Friday, 05 Saturday, 06 Sunday, 07 Monday, 08 Tuesday.
    private static final LocalDate FRIDAY = LocalDate.of(2026, 12, 4);
    private static final LocalDate MONDAY = LocalDate.of(2026, 12, 7);
    private static final LocalDate TUESDAY = LocalDate.of(2026, 12, 8);

    private final TimeslotRepository timeslots = mock(TimeslotRepository.class);
    private final HolidayRepository holidays = mock(HolidayRepository.class);
    private final TimeslotGridService grid = mock(TimeslotGridService.class);
    private ExamTimeslotService service;
    private CalendarPeriodEntity period;

    @BeforeEach
    void setUp() {
        service = new ExamTimeslotService(timeslots, holidays, grid, "2026-12-08");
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
    void keepsOnlyTheTwoExamSessionsOnWeekdays() {
        var slots = service.examSlots(period);

        // Friday, Monday, Tuesday-is-a-configured-holiday -> Friday and Monday, 6 + 9 slots each.
        assertEquals(30, slots.size());
        assertEquals(List.of(FRIDAY, MONDAY), slots.stream().map(TimeslotEntity::getDate).distinct().toList());
        var monday = slots.stream().filter(s -> s.getDate().equals(MONDAY)).toList();
        assertEquals(LocalTime.of(9, 0), monday.getFirst().getStartTime());
        assertEquals(LocalTime.of(11, 30), monday.get(5).getStartTime());
        assertEquals(LocalTime.of(13, 30), monday.get(6).getStartTime());
        assertEquals(LocalTime.of(18, 0), monday.getLast().getEndTime());
    }

    @Test
    void holidayTableDatesAreSkipped() {
        when(holidays.findByDateBetween(FRIDAY, TUESDAY))
                .thenReturn(List.of(new HolidayEntity(MONDAY, "Poya", HolidaySource.MANUAL)));

        var dates = service.examSlots(period).stream().map(TimeslotEntity::getDate).distinct().toList();

        assertEquals(List.of(FRIDAY), dates);
    }

    @Test
    @SuppressWarnings("unchecked")
    void creatingAPeriodSavesNewHolidaysAndFillsTheGrid() {
        when(holidays.findByDateBetween(MONDAY, MONDAY)).thenReturn(List.of());

        service.createFor(period, List.of(MONDAY, MONDAY));

        ArgumentCaptor<List<HolidayEntity>> saved = ArgumentCaptor.forClass(List.class);
        verify(holidays).saveAll(saved.capture());
        assertEquals(1, saved.getValue().size());
        assertEquals(MONDAY, saved.getValue().getFirst().getDate());
        assertEquals(HolidaySource.MANUAL, saved.getValue().getFirst().getSource());
        verify(grid).createGrid(FRIDAY, TUESDAY);
    }

    @Test
    @SuppressWarnings("unchecked")
    void existingHolidaysAreNotSavedAgain() {
        when(holidays.findByDateBetween(MONDAY, MONDAY))
                .thenReturn(List.of(new HolidayEntity(MONDAY, "Poya", HolidaySource.IMPORTED)));

        service.createFor(period, List.of(MONDAY));

        ArgumentCaptor<List<HolidayEntity>> saved = ArgumentCaptor.forClass(List.class);
        verify(holidays).saveAll(saved.capture());
        assertTrue(saved.getValue().isEmpty());
    }

    @Test
    void periodWithOnlyWeekendDaysIsRejected() {
        var weekend = new CalendarPeriodEntity();
        weekend.setStartingDate(LocalDate.of(2026, 12, 5));
        weekend.setEndDate(LocalDate.of(2026, 12, 6));

        assertThrows(BadRequestException.class, () -> service.createFor(weekend, List.of()));
    }
}
