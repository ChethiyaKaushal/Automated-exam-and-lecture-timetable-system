package com.university.exam_lecture_timetable.dto.response;

public record VenueDayEventDto(
        Long eventId,
        String eventType,
        String moduleCode,
        String moduleName,
        Long timetableId,
        Integer version,
        String timetableStatus
        ) {

}
