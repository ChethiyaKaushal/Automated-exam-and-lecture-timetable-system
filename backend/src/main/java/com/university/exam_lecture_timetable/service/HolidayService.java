package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.entity.HolidaySource;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Stores university-wide holidays.
 * MANUAL: Holidays added by admins.
 * IMPORTED: Sri Lankan public holidays and Poya days.
 * Existing records are not changed, so admin entries are preserved.
 */
@Service
public class HolidayService {

    /**
     * Downloads Sri Lankan public holidays from Google's calendar.
     */
    static final String SRI_LANKA_HOLIDAYS_ICS =
            "https://calendar.google.com/calendar/ical/en.lk%23holiday%40group.v.calendar.google.com/public/basic.ics";

    private static final Logger log = LoggerFactory.getLogger(HolidayService.class);
    private static final DateTimeFormatter ICS_DATE = DateTimeFormatter.BASIC_ISO_DATE;

    private final HolidayRepository holidays;
    private final List<LocalDate> configuredHolidays;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(20)).build();

    public HolidayService(HolidayRepository holidays,
                          @Value("${timetable.exam.holiday-dates:}") String holidayDates) {
        this.holidays = holidays;
        this.configuredHolidays = Arrays.stream(holidayDates.split(","))
                .map(String::trim).filter(value -> !value.isEmpty()).map(LocalDate::parse).toList();
    }

    /**
     * Saves the given dates as manual holidays.
     * Skips existing dates and returns the number added.
     */
    @Transactional
    public int saveManual(Collection<LocalDate> dates) {
        if (dates == null || dates.isEmpty()) {
            return 0;
        }
        Map<LocalDate, String> named = new LinkedHashMap<>();
        new TreeSet<>(dates).forEach(date -> named.put(date, null));
        return insertMissing(named, HolidaySource.MANUAL);
    }

    /**
     * Saves configured holiday dates as manual holidays.
     */
    @Transactional
    public int copyConfiguredHolidays() {
        return saveManual(configuredHolidays);
    }

    /**
     * Downloads Sri Lankan public holidays and saves them as imported holidays.
     */
    @Transactional
    public int importPublicHolidays(LocalDate from, LocalDate to) throws IOException {
        return importFromIcs(download(), from, to);
    }

    /**
     * Saves public holidays from the ICS calendar within the given date range.
     */
    @Transactional
    public int importFromIcs(String ics, LocalDate from, LocalDate to) {
        Map<LocalDate, String> named = new LinkedHashMap<>();
        for (var holiday : parsePublicHolidays(ics)) {
            if (!holiday.date().isBefore(from) && !holiday.date().isAfter(to)) {
                // Two holidays on one day (e.g. a Poya day on Christmas) are kept as one row.
                named.merge(holiday.date(), holiday.name(), (a, b) -> a + " / " + b);
            }
        }
        return insertMissing(named, HolidaySource.IMPORTED);
    }

    private int insertMissing(Map<LocalDate, String> named, HolidaySource source) {
        if (named.isEmpty()) {
            return 0;
        }
        var dates = new TreeSet<>(named.keySet());
        holidays.findByDateBetween(dates.first(), dates.last()).forEach(existing -> named.remove(existing.getDate()));
        holidays.saveAll(named.entrySet().stream()
                .map(entry -> new HolidayEntity(entry.getKey(), entry.getValue(), source)).toList());
        return named.size();
    }

    private String download() throws IOException {
        var request = HttpRequest.newBuilder(URI.create(SRI_LANKA_HOLIDAYS_ICS)).timeout(Duration.ofSeconds(30)).GET().build();
        try {
            var response = http.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() != 200) {
                throw new IOException("Holiday calendar returned HTTP " + response.statusCode() + ".");
            }
            return response.body();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException("Holiday calendar download was interrupted.", e);
        }
    }

    record ParsedHoliday(LocalDate date, String name) {}

    /**
     * Reads public holidays from the ICS calendar.
     * Ignores observances but keeps tentative holidays.
     */
    static List<ParsedHoliday> parsePublicHolidays(String ics) {
        // Long ICS lines are folded: a line starting with a space or tab continues the previous one.
        String text = ics.replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "");
        return Arrays.stream(text.split("BEGIN:VEVENT"))
                .skip(1)
                .map(HolidayService::parseEvent)
                .filter(holiday -> holiday != null)
                .toList();
    }

    private static ParsedHoliday parseEvent(String event) {
        String start = null;
        String summary = null;
        String description = "";
        for (String line : event.split("\n")) {
            if (line.startsWith("DTSTART")) {
                start = line.substring(line.indexOf(':') + 1).trim();
            } else if (line.startsWith("SUMMARY")) {
                summary = unescape(line.substring(line.indexOf(':') + 1).trim());
            } else if (line.startsWith("DESCRIPTION")) {
                description = unescape(line.substring(line.indexOf(':') + 1).trim());
            }
        }
        if (start == null || start.length() < 8 || !description.startsWith("Public holiday")) {
            return null;
        }
        try {
            return new ParsedHoliday(LocalDate.parse(start.substring(0, 8), ICS_DATE), summary);
        } catch (RuntimeException e) {
            log.warn("Skipping holiday with an unreadable date: {}", start);
            return null;
        }
    }

    private static String unescape(String value) {
        return value.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\");
    }
}
