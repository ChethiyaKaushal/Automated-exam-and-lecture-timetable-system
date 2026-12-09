package com.university.exam_lecture_timetable.dto.response;

import java.util.List;

public record VenueDayResponseDto(
        String date,
        String holiday,
        List<VenueDaySlotDto> slots
        ) {

}
