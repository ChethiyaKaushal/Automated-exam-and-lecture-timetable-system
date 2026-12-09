package com.university.exam_lecture_timetable.dto.response;

import java.util.List;

public record VenueDaySlotDto(
        Long slotId,
        String start,
        String end,
        String status,
        List<VenueDayEventDto> events
        ) {

}
