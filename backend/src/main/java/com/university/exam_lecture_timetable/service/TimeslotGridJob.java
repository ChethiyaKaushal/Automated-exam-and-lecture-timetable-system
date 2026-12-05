package com.university.exam_lecture_timetable.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * Adds the next day's time slots every night, so the grid always reaches 6 months ahead.
 * Also runs once at startup, so a server that was off for some days catches up.
 * Turn it off with timetable.slots.grid-job.enabled=false (tests do this).
 */
@Component
@ConditionalOnProperty(name = "timetable.slots.grid-job.enabled", havingValue = "true", matchIfMissing = true)
public class TimeslotGridJob {

    private static final Logger log = LoggerFactory.getLogger(TimeslotGridJob.class);

    private final TimeslotGridService grid;

    public TimeslotGridJob(TimeslotGridService grid) {
        this.grid = grid;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void onStartup() {
        extendDaily();
    }

    @Scheduled(cron = "0 5 0 * * *", zone = "Asia/Colombo")
    public void extendDaily() {
        try {
            int added = grid.extendRollingWindow();
            log.info("Time slot grid: added {} slots.", added);
        } catch (RuntimeException e) {
            // Never stop the app; the next run tries again. A failure here usually means
            // database/migration/2026-12-05-timeslot-grid.sql has not been run yet.
            log.error("Time slot grid: could not add slots. Has the timeslot grid migration been run?", e);
        }
    }
}
