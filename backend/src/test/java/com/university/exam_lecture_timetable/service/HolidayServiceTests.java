package com.university.exam_lecture_timetable.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.entity.HolidaySource;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class HolidayServiceTests {

    private final HolidayRepository repository = mock(HolidayRepository.class);
    private final List<HolidayEntity> table = new ArrayList<>();
    private String ics;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() throws IOException {
        // A tiny in-memory holiday table.
        when(repository.saveAll(any())).thenAnswer(call -> {
            var saved = new ArrayList<HolidayEntity>();
            ((Iterable<HolidayEntity>) call.getArgument(0)).forEach(saved::add);
            table.addAll(saved);
            return saved;
        });
        when(repository.findByDateBetween(any(), any())).thenAnswer(call -> {
            LocalDate from = call.getArgument(0);
            LocalDate to = call.getArgument(1);
            return table.stream().filter(h -> !h.getDate().isBefore(from) && !h.getDate().isAfter(to)).toList();
        });
        try (InputStream in = getClass().getResourceAsStream("/holidays/sri-lanka-sample.ics")) {
            ics = new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    private HolidayService service(String setting) {
        return new HolidayService(repository, setting);
    }

    private HolidayEntity on(LocalDate date) {
        return table.stream().filter(h -> h.getDate().equals(date)).findFirst().orElse(null);
    }

    @Test
    void parsesPublicHolidaysAndSkipsObservances() {
        var parsed = HolidayService.parsePublicHolidays(ics);

        assertEquals(6, parsed.size(), "Valentine's Day is an observance");
        assertTrue(parsed.contains(new HolidayService.ParsedHoliday(LocalDate.of(2027, 1, 22), "Duruthu Full Moon Poya Day")));
        assertTrue(parsed.stream().noneMatch(h -> h.date().equals(LocalDate.of(2027, 2, 14))));
        // Folded line "Public h" + "oliday" is read as one line.
        assertTrue(parsed.stream().anyMatch(h -> h.date().equals(LocalDate.of(2027, 4, 13))));
    }

    @Test
    void importsOnlyHolidaysInsideTheWindowAsImported() {
        int added = service("").importFromIcs(ics, LocalDate.of(2027, 1, 1), LocalDate.of(2027, 2, 28));

        assertEquals(3, added);
        assertEquals(HolidaySource.IMPORTED, on(LocalDate.of(2027, 1, 15)).getSource());
        assertEquals("Independence Day", on(LocalDate.of(2027, 2, 4)).getName());
        assertNull(on(LocalDate.of(2027, 3, 10)), "outside the window");
    }

    @Test
    void tentativeHolidaysAreKeptAndTwoOnOneDayBecomeOneRow() {
        service("").importFromIcs(ics, LocalDate.of(2027, 3, 1), LocalDate.of(2027, 3, 31));

        assertEquals("Eid al-Fitr (tentative) / Medin Full Moon Poya Day", on(LocalDate.of(2027, 3, 10)).getName());
    }

    @Test
    void secondImportAddsNothing() {
        var service = service("");
        service.importFromIcs(ics, LocalDate.of(2027, 1, 1), LocalDate.of(2027, 12, 31));

        assertEquals(0, service.importFromIcs(ics, LocalDate.of(2027, 1, 1), LocalDate.of(2027, 12, 31)));
        assertEquals(5, table.size());
    }

    @Test
    void manualHolidayIsNeverReplacedByAnImport() {
        var service = service("");
        service.saveManual(List.of(LocalDate.of(2027, 1, 22)));

        service.importFromIcs(ics, LocalDate.of(2027, 1, 1), LocalDate.of(2027, 1, 31));

        assertEquals(HolidaySource.MANUAL, on(LocalDate.of(2027, 1, 22)).getSource());
        assertEquals(HolidaySource.IMPORTED, on(LocalDate.of(2027, 1, 15)).getSource());
    }

    @Test
    void settingDatesAreCopiedOnceAsManual() {
        var service = service("2026-12-23, 2026-12-25");

        assertEquals(2, service.copyConfiguredHolidays());
        assertEquals(0, service.copyConfiguredHolidays());
        assertEquals(HolidaySource.MANUAL, on(LocalDate.of(2026, 12, 25)).getSource());
    }

    @Test
    void emptyCalendarAddsNothing() {
        assertEquals(0, service("").importFromIcs("BEGIN:VCALENDAR\nEND:VCALENDAR", LocalDate.MIN, LocalDate.MAX));
        verify(repository, never()).saveAll(any());
    }
}
