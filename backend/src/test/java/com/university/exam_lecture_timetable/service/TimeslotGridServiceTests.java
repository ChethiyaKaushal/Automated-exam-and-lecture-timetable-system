package com.university.exam_lecture_timetable.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class TimeslotGridServiceTests {

    private final TimeslotRepository repository = mock(TimeslotRepository.class);
    private final List<TimeslotEntity> stored = new ArrayList<>();
    private final TimeslotGridService grid = new TimeslotGridService(repository);

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() {
        // A tiny in-memory table: saveAll stores, findByDateBetween reads.
        when(repository.saveAll(any())).thenAnswer(call -> {
            var saved = new ArrayList<TimeslotEntity>();
            ((Iterable<TimeslotEntity>) call.getArgument(0)).forEach(saved::add);
            stored.addAll(saved);
            return saved;
        });
        when(repository.findByDateBetweenOrderByDateAscStartTimeAsc(any(), any())).thenAnswer(call -> {
            LocalDate from = call.getArgument(0);
            LocalDate to = call.getArgument(1);
            return stored.stream().filter(s -> !s.getDate().isBefore(from) && !s.getDate().isAfter(to)).toList();
        });
    }

    @Test
    void makesThirtySlotsFrom0600To2100EveryDayIncludingWeekends() {
        // 2026-12-05 is a Saturday, 2026-12-06 a Sunday.
        int added = grid.createGrid(LocalDate.of(2026, 12, 5), LocalDate.of(2026, 12, 7));

        assertEquals(90, added);
        assertEquals(DayOfWeek.SATURDAY, stored.getFirst().getDate().getDayOfWeek());
        var monday = stored.stream().filter(s -> s.getDate().equals(LocalDate.of(2026, 12, 7))).toList();
        assertEquals(30, monday.size());
        assertEquals(LocalTime.of(6, 0), monday.getFirst().getStartTime());
        assertEquals("06:00", monday.getFirst().getTimeslot());
        assertEquals(LocalTime.of(20, 30), monday.getLast().getStartTime());
        assertEquals(LocalTime.of(21, 0), monday.getLast().getEndTime());
    }

    @Test
    void secondRunAddsNothing() {
        grid.createGrid(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 3));
        assertEquals(0, grid.createGrid(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 3)));
        assertEquals(90, stored.size());
    }

    @Test
    void onlyMissingSlotsAreAdded() {
        grid.createGrid(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 1));
        assertEquals(30, grid.createGrid(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 12, 2)));
    }

    @Test
    void rangeCanCrossTheYear() {
        assertEquals(22 * 30, grid.createGrid(LocalDate.of(2026, 12, 20), LocalDate.of(2027, 1, 10)));
        assertTrue(stored.stream().anyMatch(s -> s.getDate().equals(LocalDate.of(2027, 1, 10))));
    }

    @Test
    void rollingWindowReachesSixMonthsAhead() {
        int added = grid.extendRollingWindow();

        LocalDate today = LocalDate.now(TimeslotGridService.ZONE);
        LocalDate last = today.plusMonths(6);
        assertEquals((java.time.temporal.ChronoUnit.DAYS.between(today, last) + 1) * 30, added);
        assertTrue(stored.stream().anyMatch(s -> s.getDate().equals(last)));
        assertEquals(0, grid.extendRollingWindow());
    }

    @Test
    void rejectsAReversedRange() {
        assertThrows(BadRequestException.class,
                () -> grid.createGrid(LocalDate.of(2026, 12, 2), LocalDate.of(2026, 12, 1)));
    }
}
