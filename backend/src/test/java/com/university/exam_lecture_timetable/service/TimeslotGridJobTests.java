package com.university.exam_lecture_timetable.service;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

import java.io.IOException;
import org.junit.jupiter.api.Test;

class TimeslotGridJobTests {

    private final TimeslotGridService grid = mock(TimeslotGridService.class);
    private final HolidayService holidays = mock(HolidayService.class);
    private final TimeslotGridJob job = new TimeslotGridJob(grid, holidays);

    @Test
    void failedHolidayDownloadStillCreatesSlots() throws IOException {
        when(holidays.importPublicHolidays(any(), any())).thenThrow(new IOException("no internet"));

        job.extendDaily();

        verify(grid).extendRollingWindow();
    }

    @Test
    void failedSlotsStillLoadHolidays() throws IOException {
        when(grid.extendRollingWindow()).thenThrow(new IllegalStateException("migration not run"));

        job.extendDaily();

        verify(holidays).importPublicHolidays(any(), any());
    }

    @Test
    void startupCopiesTheSettingThenRunsTheDailyWork() throws IOException {
        job.onStartup();

        var order = inOrder(holidays, grid);
        order.verify(holidays).copyConfiguredHolidays();
        order.verify(grid).extendRollingWindow();
        order.verify(holidays).importPublicHolidays(any(), any());
    }
}
