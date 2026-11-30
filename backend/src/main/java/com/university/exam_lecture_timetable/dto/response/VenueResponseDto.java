package com.university.exam_lecture_timetable.dto.response;

import com.university.exam_lecture_timetable.entity.VenueType;

public record VenueResponseDto(
        Long venueId,
        String venueName,
        VenueType venueType,
        Integer lectureCapacity,
        Integer examCapacity,
        Integer priority,
        Boolean isAvailableForExams
        ) {}
