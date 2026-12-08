package com.university.exam_lecture_timetable.service;

import java.util.List;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.university.exam_lecture_timetable.dto.request.VenueRequestDto;
import com.university.exam_lecture_timetable.dto.response.VenueBookingResponseDto;
import com.university.exam_lecture_timetable.dto.response.VenueResponseDto;
import com.university.exam_lecture_timetable.dto.response.VenueTimeslotResponseDto;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.entity.TimetableStatus;
import com.university.exam_lecture_timetable.entity.VenueAvailabilityEntity;
import com.university.exam_lecture_timetable.entity.VenueAvailabilityId;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import com.university.exam_lecture_timetable.exception.ConflictException;
import com.university.exam_lecture_timetable.exception.ResourceNotFoundException;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import com.university.exam_lecture_timetable.repository.VenueAvailabilityRepository;
import com.university.exam_lecture_timetable.repository.VenueRepository;

@Service
@Transactional
public class AdminVenueService {

    private final VenueRepository venues;
    private final VenueAvailabilityRepository availability;
    private final TimeslotRepository slots;

    public AdminVenueService(
            VenueRepository venues,
            VenueAvailabilityRepository availability,
            TimeslotRepository slots) {

        this.venues = venues;
        this.availability = availability;
        this.slots = slots;
    }

    // Find venue by ID
    private VenueEntity findVenue(Long id) {
        return venues.findById(id)
                .orElseThrow(()
                        -> new ResourceNotFoundException("Venue not found"));
    }

    // Convert Entity to Response DTO
    private VenueResponseDto toVenueResponse(VenueEntity venue) {

        return new VenueResponseDto(
                venue.getVenueId(),
                venue.getVenueName(),
                venue.getVenueType(),
                venue.getLectureCapacity(),
                venue.getExamCapacity(),
                venue.getPriority(),
                venue.getIsAvailableForExams()
        );
    }

    // Apply request data and save venue
    private VenueResponseDto saveVenue(
            VenueEntity venue,
            VenueRequestDto input) {

        venue.setVenueName(input.venueName().trim());
        venue.setVenueType(input.venueType());
        venue.setLectureCapacity(input.lectureCapacity());
        venue.setExamCapacity(input.examCapacity());
        venue.setPriority(input.priority());
        venue.setIsAvailableForExams(input.isAvailableForExams());

        return toVenueResponse(venues.saveAndFlush(venue));
    }

    // Get all venues
    @Transactional(readOnly = true)
    public List<VenueResponseDto> list() {

        return venues.findAll()
                .stream()
                .map(this::toVenueResponse)
                .toList();
    }

    // Get venue details
    @Transactional(readOnly = true)
    public VenueResponseDto detail(Long id) {

        return toVenueResponse(findVenue(id));
    }

    // Create a new venue
    public VenueResponseDto create(VenueRequestDto input) {

        return saveVenue(new VenueEntity(), input);
    }

    // Update an existing venue
    public VenueResponseDto update(
            Long id, VenueRequestDto input) {

        return saveVenue(findVenue(id), input);
    }

    // Delete venue safely
    public void delete(Long id) {

        VenueEntity venue = findVenue(id);

        if (!venue.getAllocations().isEmpty()) {
            throw new ConflictException(
                    "Venue has existing allocations. Disable it instead.");
        }

        if (!venue.getAvailabilities().isEmpty()) {
            throw new ConflictException(
                    "Remove venue availability records before deleting.");
        }

        venues.delete(venue);
        venues.flush();
    }

    // Convert Timeslot Entity to Response DTO
    private VenueTimeslotResponseDto toSlotResponse(
            TimeslotEntity slot) {

        return new VenueTimeslotResponseDto(
                slot.getTimeslotId(),
                // Slots belong to the shared grid, not to one period.
                null,
                slot.getDate().toString(),
                slot.getStartTime() == null
                ? null
                : slot.getStartTime().toString(),
                slot.getEndTime() == null
                ? null
                : slot.getEndTime().toString(),
                slot.getTimeslot()
        );
    }

    // Get all timeslots
    @Transactional(readOnly = true)
    public List<VenueTimeslotResponseDto> timeslots() {

        return slots.findAll()
                .stream()
                .map(this::toSlotResponse)
                .toList();
    }

    // Get blocked timeslots for a venue
    @Transactional(readOnly = true)
    public List<VenueTimeslotResponseDto> blocks(Long id) {

        findVenue(id);

        return availability
                .findByIdVenueIdAndIsAvailableFalse(id)
                .stream()
                .map(row -> toSlotResponse(row.getTimeslot()))
                .toList();
    }

    // Block a venue for a specific timeslot
    public void block(Long id, Long slotId) {

        VenueEntity venue = findVenue(id);

        TimeslotEntity slot = slots.findById(slotId)
                .orElseThrow(()
                        -> new ResourceNotFoundException("Timeslot not found"));

        boolean alreadyAllocated = venue.getAllocations()
                .stream()
                .anyMatch(allocation
                        -> allocation.getEvent()
                                .getEventSlots()
                                .stream()
                                .anyMatch(eventSlot
                                        -> eventSlot.getTimeslot()
                                                .getTimeslotId()
                                                .equals(slotId)));

        if (alreadyAllocated) {
            throw new ConflictException(
                    "This timeslot already has a venue allocation.");
        }

        VenueAvailabilityId key
                = new VenueAvailabilityId(id, slotId);

        VenueAvailabilityEntity record = availability
                .findById(key)
                .orElseGet(()
                        -> new VenueAvailabilityEntity(venue, slot, false));

        record.setIsAvailable(false);

        availability.saveAndFlush(record);
    }

    // Unblock a venue timeslot
    public void unblock(Long id, Long slotId) {

        findVenue(id);

        VenueAvailabilityId key
                = new VenueAvailabilityId(id, slotId);

        availability.findById(key)
                .filter(record -> !record.getIsAvailable())
                .ifPresent(availability::delete);
    }
    // Retrieve saved venue bookings

    @Transactional(readOnly = true)
    public List<VenueBookingResponseDto> bookings(Long venueId) {

        VenueEntity venue = findVenue(venueId);

        return venue.getAllocations()
                .stream()
                .filter(allocation
                        -> allocation.getEvent()
                                .getTimetable()
                                .getStatus() != TimetableStatus.ARCHIVED)
                .flatMap(allocation -> {

                    var event = allocation.getEvent();
                    var timetable = event.getTimetable();

                    return event.getEventSlots()
                            .stream()
                            .map(eventSlot -> {

                                TimeslotEntity slot = eventSlot.getTimeslot();

                                return new VenueBookingResponseDto(
                                        venue.getVenueId(),
                                        slot.getTimeslotId(),
                                        timetable.getPeriod().getPeriodId(),
                                        event.getEventId(),
                                        slot.getDate().toString(),
                                        slot.getStartTime() == null
                                        ? null
                                        : slot.getStartTime().toString(),
                                        slot.getEndTime() == null
                                        ? null
                                        : slot.getEndTime().toString(),
                                        timetable.getTimetableId(),
                                        timetable.getVersionNum(),
                                        timetable.getStatus().name()
                                );
                            });
                })
                .distinct()
                .toList();

    }
}
