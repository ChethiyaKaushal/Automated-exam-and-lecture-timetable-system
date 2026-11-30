package com.university.exam_lecture_timetable.dto.request;

import com.university.exam_lecture_timetable.entity.VenueType;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.constraints.Size;

public record VenueRequestDto(
        @NotBlank
        @Size(max = 255)
        String venueName,
        @NotNull
        VenueType venueType,
        @NotNull
        @PositiveOrZero
        Integer lectureCapacity,
        @PositiveOrZero
        Integer examCapacity,
        @NotNull
        @PositiveOrZero
        Integer priority,
        @NotNull
        Boolean isAvailableForExams
        ) {}
