package com.university.exam_lecture_timetable.controller;

import java.time.LocalDate;
import java.util.List;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.university.exam_lecture_timetable.dto.response.HolidayResponseDto;
import com.university.exam_lecture_timetable.service.AdminHolidayService;

@RestController
@RequestMapping("/api/admin/holidays")
public class AdminHolidayController {

    private final AdminHolidayService holidayService;

    public AdminHolidayController(
            AdminHolidayService holidayService) {

        this.holidayService = holidayService;
    }

    @GetMapping
    public List<HolidayResponseDto> list(
            @RequestParam("from") LocalDate from,
            @RequestParam("to") LocalDate to) {

        return holidayService.list(from, to);
    }
}
