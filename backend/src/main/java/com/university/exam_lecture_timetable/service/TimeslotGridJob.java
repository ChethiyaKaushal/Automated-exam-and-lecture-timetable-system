package com.university.exam_lecture_timetable.service;

import java.time.LocalDate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Every night: adds the next day's time slots, so the grid always reaches 6 months ahead, and loads the
 * Sri Lanka public holidays for the same window. Also runs once at startup (then it also copies the
 * timetable.exam.holiday-dates setting into the holiday table), so a server that was off catches up.
 * Turn it off with timetable.slots.grid-job.enabled=false (tests do this).
 */
@Component
@ConditionalOnProperty(name = "timetable.slots.grid-job.enabled", havingValue = "true", matchIfMissing = true)
public class TimeslotGridJob {

    private static final Logger log = LoggerFactory.getLogger(TimeslotGridJob.class);

    private final TimeslotGridService grid;
    private final HolidayService holidays;

    public TimeslotGridJob(TimeslotGridService grid, HolidayService holidays) {
        this.grid = grid;
        this.holidays = holidays;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void onStartup() {
        try {
            int added = holidays.copyConfiguredHolidays();
            log.info("Holidays: copied {} dates from timetable.exam.holiday-dates.", added);
        } catch (RuntimeException e) {
            log.error("Holidays: could not copy timetable.exam.holiday-dates into the holiday table.", e);
        }
        extendDaily();
    }

    @Scheduled(cron = "0 5 0 * * *", zone = "Asia/Colombo")
    public void extendDaily() {
        // Each step is on its own: a failed holiday download never stops the slots, and the other way round.
        try {
            int added = grid.extendRollingWindow();
            log.info("Time slot grid: added {} slots.", added);
        } catch (RuntimeException e) {
            // Usually means database/migration/2026-12-05-timeslot-grid.sql has not been run yet.
            log.error("Time slot grid: could not add slots. Has the timeslot grid migration been run?", e);
        }
        LocalDate today = LocalDate.now(TimeslotGridService.ZONE);
        try {
            int added = holidays.importPublicHolidays(today, today.plus(TimeslotGridService.AHEAD));
            log.info("Holidays: imported {} public holidays.", added);
        } catch (Exception e) {
            // No internet or the calendar is down: try again tomorrow.
            log.warn("Holidays: could not load the Sri Lanka holiday calendar ({}). Will try again tomorrow.",
                    e.getMessage());
        }
    }
}
