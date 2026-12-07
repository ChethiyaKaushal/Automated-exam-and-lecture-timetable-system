package com.university.exam_lecture_timetable.service;

import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;

class ExamTimeslotServiceTests {

    private TimeslotRepository repository;
    private ExamTimeslotService service;
    private List<TimeslotEntity> savedSlots;

    @BeforeEach
    void setUp() {

        repository = mock(TimeslotRepository.class);

        service = new ExamTimeslotService(
                repository, "2026-12-25"
        );

        savedSlots = new ArrayList<>();

        when(repository.saveAll(any()))
                .thenAnswer(invocation -> {

                    Iterable<TimeslotEntity> slots
                            = invocation.getArgument(0);

                    slots.forEach(savedSlots::add);

                    return savedSlots;
                });
    }

    private CalendarPeriodEntity period(
            LocalDate start,
            LocalDate end) {

        CalendarPeriodEntity period
                = new CalendarPeriodEntity();

        period.setStartingDate(start);
        period.setEndDate(end);

        return period;
    }

    private CalendarPeriodEntity singleDay() {

        LocalDate date = LocalDate.of(2026, 12, 21);

        return period(date, date);
    }

    // TC-TS-01
    @Test
    void generatesFifteenSlotsPerWorkingDay() {

        service.createFor(singleDay(), List.of());

        assertEquals(15, savedSlots.size());

        verify(repository, times(1)).saveAll(any());
    }

    // TC-TS-02
    @Test
    void everySlotHasThirtyMinuteDuration() {

        service.createFor(singleDay(), List.of());

        for (TimeslotEntity slot : savedSlots) {

            long minutes = Duration.between(
                    slot.getStartTime(),
                    slot.getEndTime()
            ).toMinutes();

            assertEquals(30, minutes);
        }
    }

    // TC-TS-03
    @Test
    void generatesSixMorningSlots() {

        service.createFor(singleDay(), List.of());

        long count = savedSlots.stream()
                .filter(slot
                        -> slot.getStartTime()
                                .isBefore(LocalTime.NOON))
                .count();

        assertEquals(6, count);

        assertEquals(
                LocalTime.of(9, 0),
                savedSlots.get(0).getStartTime()
        );

        assertEquals(
                LocalTime.NOON,
                savedSlots.get(5).getEndTime()
        );
    }

    // TC-TS-04
    @Test
    void generatesNineAfternoonSlots() {

        service.createFor(singleDay(), List.of());

        long count = savedSlots.stream()
                .filter(slot
                        -> !slot.getStartTime()
                                .isBefore(LocalTime.of(13, 30)))
                .count();

        assertEquals(9, count);

        assertEquals(
                LocalTime.of(13, 30),
                savedSlots.get(6).getStartTime()
        );

        assertEquals(
                LocalTime.of(18, 0),
                savedSlots.get(14).getEndTime()
        );
    }

    // TC-TS-05
    @Test
    void excludesLunchBreak() {

        service.createFor(singleDay(), List.of());

        boolean overlapsLunch = savedSlots.stream()
                .anyMatch(slot
                        -> slot.getStartTime()
                                .isBefore(LocalTime.of(13, 30))
                        && slot.getEndTime()
                                .isAfter(LocalTime.NOON)
                );

        assertFalse(overlapsLunch);
    }

    // TC-TS-06
    @Test
    void excludesWeekends() {

        // Friday to Monday
        var period = period(
                LocalDate.of(2026, 12, 18),
                LocalDate.of(2026, 12, 21)
        );

        service.createFor(period, List.of());

        assertEquals(30, savedSlots.size());

        assertTrue(savedSlots.stream().allMatch(slot
                -> slot.getDate().equals(
                        LocalDate.of(2026, 12, 18))
                || slot.getDate().equals(
                        LocalDate.of(2026, 12, 21))
        ));
    }

    // TC-TS-07
    @Test
    void excludesConfiguredHolidays() {

        var period = period(
                LocalDate.of(2026, 12, 24),
                LocalDate.of(2026, 12, 25)
        );

        service.createFor(period, List.of());

        assertEquals(15, savedSlots.size());

        assertTrue(savedSlots.stream().allMatch(slot
                -> slot.getDate().equals(
                        LocalDate.of(2026, 12, 24))
        ));
    }

    // TC-TS-08
    @Test
    void excludesRequestedHolidays() {

        var period = period(
                LocalDate.of(2026, 12, 21),
                LocalDate.of(2026, 12, 23)
        );

        LocalDate holiday
                = LocalDate.of(2026, 12, 22);

        service.createFor(period, List.of(holiday));

        assertEquals(30, savedSlots.size());

        assertTrue(savedSlots.stream().noneMatch(slot
                -> slot.getDate().equals(holiday)
        ));
    }

    // TC-TS-09
    @Test
    void includesBothPeriodBoundaries() {

        LocalDate start
                = LocalDate.of(2026, 12, 21);

        LocalDate end
                = LocalDate.of(2026, 12, 22);

        service.createFor(
                period(start, end),
                List.of()
        );

        assertEquals(30, savedSlots.size());

        assertEquals(
                start,
                savedSlots.get(0).getDate()
        );

        assertEquals(
                end,
                savedSlots.get(29).getDate()
        );
    }

    // TC-TS-10
    @Test
    void rejectsWeekendOnlyPeriod() {

        var period = period(
                LocalDate.of(2026, 12, 19),
                LocalDate.of(2026, 12, 20)
        );

        assertThrows(
                BadRequestException.class,
                () -> service.createFor(period, List.of())
        );

        verify(repository, never()).saveAll(any());
    }

    // TC-TS-11
    @Test
    void rejectsHolidayOnlyPeriod() {

        LocalDate holiday
                = LocalDate.of(2026, 12, 25);

        assertThrows(
                BadRequestException.class,
                () -> service.createFor(
                        period(holiday, holiday),
                        List.of()
                )
        );

        verify(repository, never()).saveAll(any());
    }

    // TC-TS-12
    @Test
    void generatedSlotsHaveNoDuplicateDateAndTime() {

        service.createFor(singleDay(), List.of());

        long uniqueCount = savedSlots.stream()
                .map(slot
                        -> slot.getDate() + " "
                        + slot.getStartTime())
                .distinct()
                .count();

        assertEquals(savedSlots.size(), uniqueCount);
    }
}
