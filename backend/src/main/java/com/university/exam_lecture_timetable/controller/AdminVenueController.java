//package com.university.exam_lecture_timetable.controller;
//
//import java.time.LocalDate;
//import java.util.List;
//import java.util.Map;
//
//import org.springframework.http.HttpStatus;
//import org.springframework.http.ResponseEntity;
//import org.springframework.web.bind.annotation.DeleteMapping;
//import org.springframework.web.bind.annotation.ExceptionHandler;
//import org.springframework.web.bind.annotation.GetMapping;
//import org.springframework.web.bind.annotation.PathVariable;
//import org.springframework.web.bind.annotation.PostMapping;
//import org.springframework.web.bind.annotation.PutMapping;
//import org.springframework.web.bind.annotation.RequestBody;
//import org.springframework.web.bind.annotation.RequestMapping;
//import org.springframework.web.bind.annotation.RequestParam;
//import org.springframework.web.bind.annotation.ResponseStatus;
//import org.springframework.web.bind.annotation.RestController;
//
//import com.university.exam_lecture_timetable.dto.request.VenueRequestDto;
//import com.university.exam_lecture_timetable.dto.response.VenueBookingResponseDto;
//import com.university.exam_lecture_timetable.dto.response.VenueDayResponseDto;
//import com.university.exam_lecture_timetable.dto.response.VenueResponseDto;
//import com.university.exam_lecture_timetable.dto.response.VenueTimeslotResponseDto;
//import com.university.exam_lecture_timetable.exception.ConflictException;
//import com.university.exam_lecture_timetable.service.AdminVenueService;
//
//import jakarta.validation.Valid;
//
//@RestController
//@RequestMapping("/api/admin/venues")
//public class AdminVenueController {
//
//    private final AdminVenueService venueService;
//
//    public AdminVenueController(AdminVenueService venueService) {
//        this.venueService = venueService;
//    }
//
//    // Get all venues
//    @GetMapping
//    public List<VenueResponseDto> list() {
//        return venueService.list();
//    }
//
//    // Get venue details
//    @GetMapping("/{id}")
//    public VenueResponseDto detail(@PathVariable Long id) {
//        return venueService.detail(id);
//    }
//
//    // Create a new venue
//    @PostMapping
//    @ResponseStatus(HttpStatus.CREATED)
//    public VenueResponseDto create(
//            @Valid @RequestBody VenueRequestDto input) {
//
//        return venueService.create(input);
//    }
//
//    // Update an existing venue
//    @PutMapping("/{id}")
//    public VenueResponseDto update(
//            @PathVariable Long id,
//            @Valid @RequestBody VenueRequestDto input) {
//
//        return venueService.update(id, input);
//    }
//
//    // Delete a venue
//    @DeleteMapping("/{id}")
//    @ResponseStatus(HttpStatus.NO_CONTENT)
//    public void delete(@PathVariable Long id) {
//        venueService.delete(id);
//    }
//
//    @GetMapping("/{id}/day")
//    public VenueDayResponseDto day(
//            @PathVariable Long id,
//            @RequestParam("date") LocalDate date) {
//
//        return venueService.day(id, date);
//    }
//
//    @GetMapping("/dates")
//    public List<LocalDate> availableDates(
//            @RequestParam("from") LocalDate from,
//            @RequestParam("to") LocalDate to) {
//
//        return venueService.availableDates(from, to);
//    }
//
//    // Get all timeslots
//    @GetMapping("/timeslots")
//    public List<VenueTimeslotResponseDto> timeslots() {
//        return venueService.timeslots();
//    }
//
//    // Get blocked timeslots
//    @GetMapping("/{id}/blocks")
//    public List<VenueTimeslotResponseDto> blocks(
//            @PathVariable Long id) {
//
//        return venueService.blocks(id);
//    }
//
//    // Block a timeslot
//    @PutMapping("/{id}/blocks/{slotId}")
//    @ResponseStatus(HttpStatus.NO_CONTENT)
//    public void block(
//            @PathVariable Long id,
//            @PathVariable Long slotId) {
//
//        venueService.block(id, slotId);
//    }
//
//    // Unblock a timeslot
//    @DeleteMapping("/{id}/blocks/{slotId}")
//    @ResponseStatus(HttpStatus.NO_CONTENT)
//    public void unblock(
//            @PathVariable Long id,
//            @PathVariable Long slotId) {
//
//        venueService.unblock(id, slotId);
//    }
//
//    // Handle business rule conflicts
//    @ExceptionHandler(ConflictException.class)
//    public ResponseEntity<Map<String, Object>> handleVenueConflict(
//            ConflictException ex) {
//
//        return ResponseEntity
//                .status(HttpStatus.CONFLICT)
//                .body(Map.of(
//                        "status", 409,
//                        "error", "Conflict",
//                        "message", ex.getMessage()
//                ));
//    }
//    // Get saved bookings for a venue
//
//    @GetMapping("/{id}/bookings")
//    public List<VenueBookingResponseDto> bookings(
//            @PathVariable Long id) {
//
//        return venueService.bookings(id);
//    }
//}


package com.university.exam_lecture_timetable.controller;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import com.university.exam_lecture_timetable.dto.request.VenueRequestDto;
import com.university.exam_lecture_timetable.dto.request.VenueUnavailabilityRequestDto;
import com.university.exam_lecture_timetable.dto.response.VenueBookingResponseDto;
import com.university.exam_lecture_timetable.dto.response.VenueDayResponseDto;
import com.university.exam_lecture_timetable.dto.response.VenueResponseDto;
import com.university.exam_lecture_timetable.dto.response.VenueTimeslotResponseDto;
import com.university.exam_lecture_timetable.exception.ConflictException;
import com.university.exam_lecture_timetable.service.AdminVenueService;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/admin/venues")
public class AdminVenueController {

    private final AdminVenueService venueService;

    public AdminVenueController(AdminVenueService venueService) {
        this.venueService = venueService;
    }

    // Get all venues
    @GetMapping
    public List<VenueResponseDto> list() {
        return venueService.list();
    }

    // Get venue details
    @GetMapping("/{id}")
    public VenueResponseDto detail(@PathVariable Long id) {
        return venueService.detail(id);
    }

    // Create a new venue
    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public VenueResponseDto create(
            @Valid @RequestBody VenueRequestDto input) {

        return venueService.create(input);
    }

    // Update an existing venue
    @PutMapping("/{id}")
    public VenueResponseDto update(
            @PathVariable Long id,
            @Valid @RequestBody VenueRequestDto input) {

        return venueService.update(id, input);
    }

    // Delete a venue
    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void delete(@PathVariable Long id) {
        venueService.delete(id);
    }

    @GetMapping("/{id}/day")
    public VenueDayResponseDto day(
            @PathVariable Long id,
            @RequestParam("date") LocalDate date) {

        return venueService.day(id, date);
    }

    @GetMapping("/dates")
    public List<LocalDate> availableDates(
            @RequestParam("from") LocalDate from,
            @RequestParam("to") LocalDate to) {

        return venueService.availableDates(from, to);
    }

    // Get all timeslots
    @GetMapping("/timeslots")
    public List<VenueTimeslotResponseDto> timeslots() {
        return venueService.timeslots();
    }

    // Get blocked timeslots
    @GetMapping("/{id}/blocks")
    public List<VenueTimeslotResponseDto> blocks(
            @PathVariable Long id) {

        return venueService.blocks(id);
    }

    // Block a timeslot
    @PutMapping("/{id}/blocks/{slotId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void block(
            @PathVariable Long id,
            @PathVariable Long slotId) {

        venueService.block(id, slotId);
    }

    // Block every timeslot in a period of one date
    @PostMapping("/{id}/blocks")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void blockPeriod(
            @PathVariable Long id,
            @Valid @RequestBody VenueUnavailabilityRequestDto input) {

        venueService.blockPeriod(id, input);
    }

    // Unblock a timeslot
    @DeleteMapping("/{id}/blocks/{slotId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void unblock(
            @PathVariable Long id,
            @PathVariable Long slotId) {

        venueService.unblock(id, slotId);
    }

    // Handle business rule conflicts
    @ExceptionHandler(ConflictException.class)
    public ResponseEntity<Map<String, Object>> handleVenueConflict(
            ConflictException ex) {

        return ResponseEntity
                .status(HttpStatus.CONFLICT)
                .body(Map.of(
                        "status", 409,
                        "error", "Conflict",
                        "message", ex.getMessage()
                ));
    }
    // Get saved bookings for a venue

    @GetMapping("/{id}/bookings")
    public List<VenueBookingResponseDto> bookings(
            @PathVariable Long id) {

        return venueService.bookings(id);
    }
}