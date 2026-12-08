package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.Period;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * The shared time grid: 30-minute slots from 06:00 to 21:00 on every day, weekends included.
 * Lecture timetables, exam timetables and venue bookings all use these slots; each of them picks
 * the slots it needs (e.g. ExamTimeslotService keeps only the exam sessions).
 */
@Service
public class TimeslotGridService {

    static final LocalTime DAY_START = LocalTime.of(6, 0);
    static final LocalTime DAY_END = LocalTime.of(21, 0);
    static final int SLOT_MINUTES = 30;
    /** The daily job keeps slots from today up to this far ahead. */
    static final Period AHEAD = Period.ofMonths(6);
    static final ZoneId ZONE = ZoneId.of("Asia/Colombo");

    private static final DateTimeFormatter LABEL = DateTimeFormatter.ofPattern("HH:mm");

    private final TimeslotRepository timeslots;

    public TimeslotGridService(TimeslotRepository timeslots) {
        this.timeslots = timeslots;
    }

    /**
     * Creates the missing grid slots for every date in [from, to]. Slots that already exist are
     * skipped, so running it twice adds nothing. Returns the number of slots added.
     */
    @Transactional
    public int createGrid(LocalDate from, LocalDate to) {
        if (from == null || to == null || to.isBefore(from)) {
            throw new BadRequestException("Choose a valid date range for the time slots.");
        }
        Set<String> existing = new HashSet<>();
        for (TimeslotEntity slot : timeslots.findByDateBetweenOrderByDateAscStartTimeAsc(from, to)) {
            existing.add(key(slot.getDate(), slot.getStartTime()));
        }
        List<TimeslotEntity> missing = new ArrayList<>();
        for (LocalDate date = from; !date.isAfter(to); date = date.plusDays(1)) {
            for (LocalTime time = DAY_START; time.isBefore(DAY_END); time = time.plusMinutes(SLOT_MINUTES)) {
                if (!existing.contains(key(date, time))) {
                    missing.add(slot(date, time));
                }
            }
        }
        timeslots.saveAll(missing);
        return missing.size();
    }

    /** Keeps the grid filled from today up to today + AHEAD. Returns the number of slots added. */
    @Transactional
    public int extendRollingWindow() {
        LocalDate today = LocalDate.now(ZONE);
        return createGrid(today, today.plus(AHEAD));
    }

    private static TimeslotEntity slot(LocalDate date, LocalTime start) {
        TimeslotEntity slot = new TimeslotEntity();
        slot.setDate(date);
        slot.setStartTime(start);
        slot.setEndTime(start.plusMinutes(SLOT_MINUTES));
        slot.setTimeslot(start.format(LABEL));
        return slot;
    }

    private static String key(LocalDate date, LocalTime start) {
        return date + "T" + start;
    }
}
