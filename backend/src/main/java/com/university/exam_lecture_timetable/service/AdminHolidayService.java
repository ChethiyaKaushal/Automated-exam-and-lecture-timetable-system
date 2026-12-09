package com.university.exam_lecture_timetable.service;

import java.time.LocalDate;
import java.util.Comparator;
import java.util.List;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.university.exam_lecture_timetable.dto.response.HolidayResponseDto;
import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.repository.HolidayRepository;

@Service
public class AdminHolidayService {

    private final HolidayRepository holidays;

    public AdminHolidayService(HolidayRepository holidays) {
        this.holidays = holidays;
    }

    @Transactional(readOnly = true)
    public List<HolidayResponseDto> list(
            LocalDate from, LocalDate to) {

        if (from.isAfter(to)) {
            throw new BadRequestException(
                    "From date must not be after to date.");
        }

        return holidays.findByDateBetween(from, to)
                .stream()
                .sorted(Comparator.comparing(HolidayEntity::getDate))
                .map(holiday -> new HolidayResponseDto(
                        holiday.getDate().toString(),
                        holiday.getName()))
                .toList();
    }
}
