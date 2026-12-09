package com.university.exam_lecture_timetable.dto.request;

import java.time.LocalDate;
import java.time.LocalTime;

import jakarta.validation.constraints.NotNull;

// Blocks every timeslot of one venue between start and end on one date.
public record VenueUnavailabilityRequestDto(
        @NotNull LocalDate date,
        @NotNull LocalTime start,
        @NotNull LocalTime end
) {

}