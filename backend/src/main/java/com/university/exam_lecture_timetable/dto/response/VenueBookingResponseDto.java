package com.university.exam_lecture_timetable.dto.response;

public record VenueBookingResponseDto(
        Long venueId,
        Long timeslotId,
        Long periodId,
        Long eventId,
        String date,
        String startTime,
        String endTime,
        Long timetableId,
        Integer version,
        String timetableStatus
        ) {

}
