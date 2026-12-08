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
 * Creates 30-minute slots from 06:00 to 21:00 every day,
 * including weekends, for lectures, exams and venue bookings.
 */
@Service
public class TimeslotGridService {

    static final LocalTime DAY_START = LocalTime.of(6, 0);
    static final LocalTime DAY_END = LocalTime.of(21, 0);
    static final int SLOT_MINUTES = 30;
    static final Period AHEAD = Period.ofMonths(6);
    static final ZoneId ZONE = ZoneId.of("Asia/Colombo");

    private static final DateTimeFormatter LABEL = DateTimeFormatter.ofPattern("HH:mm");

    private final TimeslotRepository timeslots;

    public TimeslotGridService(TimeslotRepository timeslots) {
        this.timeslots = timeslots;
    }

    /**
     * Creates missing slots within the given date range.
     * Skips existing slots and returns the number of slots added.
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

    /**
     * Fills missing slots from today up to the specified future date(6 months).
     * Returns the number of slots added.
     */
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
