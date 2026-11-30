package com.university.exam_lecture_timetable.dto.response;

public record VenueTimeslotResponseDto(
        Long timeslotId,
        Long periodId,
        String date,
        String startTime,
        String endTime,
        String timeslot
        ) {}
