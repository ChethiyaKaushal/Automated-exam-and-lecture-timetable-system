//package com.university.exam_lecture_timetable.service;
//
//import java.time.LocalDate;
//import java.time.LocalTime;
//import java.util.List;
//import java.util.Optional;
//
//import static org.junit.jupiter.api.Assertions.assertEquals;
//import static org.junit.jupiter.api.Assertions.assertNull;
//import static org.junit.jupiter.api.Assertions.assertThrows;
//import static org.junit.jupiter.api.Assertions.assertTrue;
//import org.junit.jupiter.api.BeforeEach;
//import org.junit.jupiter.api.Test;
//import static org.mockito.Mockito.mock;
//import static org.mockito.Mockito.verify;
//import static org.mockito.Mockito.when;
//
//import com.university.exam_lecture_timetable.entity.HolidayEntity;
//import com.university.exam_lecture_timetable.entity.TimeslotEntity;
//import com.university.exam_lecture_timetable.entity.TimetableStatus;
//import com.university.exam_lecture_timetable.entity.VenueEntity;
//import com.university.exam_lecture_timetable.exception.ResourceNotFoundException;
//import com.university.exam_lecture_timetable.repository.EventAllocationRepository;
//import com.university.exam_lecture_timetable.repository.HolidayRepository;
//import com.university.exam_lecture_timetable.repository.TimeslotRepository;
//import com.university.exam_lecture_timetable.repository.VenueAvailabilityRepository;
//import com.university.exam_lecture_timetable.repository.VenueRepository;
//
//class AdminVenueServiceTests {
//
//    private VenueRepository venues;
//    private VenueAvailabilityRepository availability;
//    private TimeslotRepository slots;
//    private EventAllocationRepository allocations;
//    private HolidayRepository holidays;
//
//    private AdminVenueService service;
//
//    private static final Long VENUE_ID = 1L;
//    private static final Long SLOT_ID = 10L;
//
//    private static final LocalDate DATE
//            = LocalDate.of(2035, 1, 10);
//
//    @BeforeEach
//    void setUp() {
//        venues = mock(VenueRepository.class);
//        availability = mock(VenueAvailabilityRepository.class);
//        slots = mock(TimeslotRepository.class);
//        allocations = mock(EventAllocationRepository.class);
//        holidays = mock(HolidayRepository.class);
//
//        service = new AdminVenueService(
//                venues,
//                availability,
//                slots,
//                allocations,
//                holidays
//        );
//
//        VenueEntity venue = mock(VenueEntity.class);
//
//        when(venues.findById(VENUE_ID))
//                .thenReturn(Optional.of(venue));
//
//        TimeslotEntity slot = mock(TimeslotEntity.class);
//
//        when(slot.getTimeslotId()).thenReturn(SLOT_ID);
//        when(slot.getStartTime()).thenReturn(LocalTime.of(6, 0));
//        when(slot.getEndTime()).thenReturn(LocalTime.of(6, 30));
//
//        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(
//                DATE, DATE))
//                .thenReturn(List.of(slot));
//
//        when(holidays.findByDateBetween(DATE, DATE))
//                .thenReturn(List.of());
//
//        when(availability.findBlockedSlotIdsForDay(
//                VENUE_ID, DATE))
//                .thenReturn(List.of());
//
//        when(allocations.findBookingsForDay(
//                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
//                .thenReturn(List.of());
//    }
//
//    private EventAllocationRepository.DayBooking booking(
//            Long eventId, String moduleCode) {
//
//        var booking = mock(
//                EventAllocationRepository.DayBooking.class);
//
//        when(booking.getSlotId()).thenReturn(SLOT_ID);
//        when(booking.getEventId()).thenReturn(eventId);
//        when(booking.getEventType()).thenReturn("EXAM");
//        when(booking.getModuleCode()).thenReturn(moduleCode);
//        when(booking.getModuleName()).thenReturn("Test Module");
//        when(booking.getTimetableId()).thenReturn(100L);
//        when(booking.getVersion()).thenReturn(2);
//        when(booking.getTimetableStatus())
//                .thenReturn(TimetableStatus.PUBLISHED);
//
//        return booking;
//    }
//
//    @Test
//    void returnsAvailableSlot() {
//        var result = service.day(VENUE_ID, DATE);
//
//        assertEquals(DATE.toString(), result.date());
//        assertEquals(1, result.slots().size());
//        assertEquals("AVAILABLE", result.slots().get(0).status());
//        assertEquals("06:00", result.slots().get(0).start());
//        assertEquals("06:30", result.slots().get(0).end());
//        assertTrue(result.slots().get(0).events().isEmpty());
//    }
//
//    @Test
//    void returnsBlockedSlot() {
//        when(availability.findBlockedSlotIdsForDay(
//                VENUE_ID, DATE))
//                .thenReturn(List.of(SLOT_ID));
//
//        var result = service.day(VENUE_ID, DATE);
//
//        assertEquals("BLOCKED", result.slots().get(0).status());
//        assertTrue(result.slots().get(0).events().isEmpty());
//    }
//
//    @Test
//    void returnsBookedSlotWithEventDetails() {
//
//        var eventBooking = booking(101L, "CS2012");
//
//        when(allocations.findBookingsForDay(
//                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
//                .thenReturn(List.of(eventBooking));
//
//        var result = service.day(VENUE_ID, DATE);
//        var slot = result.slots().get(0);
//
//        assertEquals("BOOKED", slot.status());
//        assertEquals(1, slot.events().size());
//
//        var event = slot.events().get(0);
//
//        assertEquals(101L, event.eventId());
//        assertEquals("CS2012", event.moduleCode());
//        assertEquals("Test Module", event.moduleName());
//        assertEquals("EXAM", event.eventType());
//        assertEquals(100L, event.timetableId());
//        assertEquals(2, event.version());
//        assertEquals("PUBLISHED", event.timetableStatus());
//    }
//
//    @Test
//    void returnsMultipleEventsInSameSlot() {
//
//        var firstBooking = booking(101L, "CS2012");
//        var secondBooking = booking(102L, "CS2022");
//
//        when(allocations.findBookingsForDay(
//                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
//                .thenReturn(List.of(
//                        firstBooking,
//                        secondBooking
//                ));
//
//        var result = service.day(VENUE_ID, DATE);
//        var slot = result.slots().get(0);
//
//        assertEquals("BOOKED", slot.status());
//        assertEquals(2, slot.events().size());
//
//        assertEquals(
//                List.of("CS2012", "CS2022"),
//                slot.events().stream()
//                        .map(event -> event.moduleCode())
//                        .toList()
//        );
//    }
//
//    @Test
//    void bookedStatusTakesPriorityOverBlocked() {
//
//        var eventBooking = booking(101L, "CS2012");
//
//        when(availability.findBlockedSlotIdsForDay(
//                VENUE_ID, DATE))
//                .thenReturn(List.of(SLOT_ID));
//
//        when(allocations.findBookingsForDay(
//                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
//                .thenReturn(List.of(eventBooking));
//
//        var result = service.day(VENUE_ID, DATE);
//
//        assertEquals("BOOKED", result.slots().get(0).status());
//        assertEquals(1, result.slots().get(0).events().size());
//    }
//
//    @Test
//    void requestsBookingsExcludingArchivedTimetables() {
//        var result = service.day(VENUE_ID, DATE);
//
//        verify(allocations).findBookingsForDay(
//                VENUE_ID, DATE, TimetableStatus.ARCHIVED);
//
//        assertEquals("AVAILABLE", result.slots().get(0).status());
//    }
//
//    @Test
//    void returnsHolidayName() {
//        HolidayEntity holiday = mock(HolidayEntity.class);
//
//        when(holiday.getName()).thenReturn("University Holiday");
//
//        when(holidays.findByDateBetween(DATE, DATE))
//                .thenReturn(List.of(holiday));
//
//        var result = service.day(VENUE_ID, DATE);
//
//        assertEquals("University Holiday", result.holiday());
//    }
//
//    @Test
//    void returnsNullWhenDateIsNotHoliday() {
//        var result = service.day(VENUE_ID, DATE);
//
//        assertNull(result.holiday());
//    }
//
//    @Test
//    void returnsEmptyListWhenDateHasNoSlots() {
//        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(
//                DATE, DATE))
//                .thenReturn(List.of());
//
//        var result = service.day(VENUE_ID, DATE);
//
//        assertTrue(result.slots().isEmpty());
//    }
//
//    @Test
//    void rejectsUnknownVenue() {
//        when(venues.findById(999L))
//                .thenReturn(Optional.empty());
//
//        assertThrows(
//                ResourceNotFoundException.class,
//                () -> service.day(999L, DATE)
//        );
//    }
//}


package com.university.exam_lecture_timetable.service;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import org.mockito.ArgumentCaptor;

import com.university.exam_lecture_timetable.dto.request.VenueUnavailabilityRequestDto;
import com.university.exam_lecture_timetable.entity.HolidayEntity;
import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import com.university.exam_lecture_timetable.entity.TimetableStatus;
import com.university.exam_lecture_timetable.entity.VenueAvailabilityEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import com.university.exam_lecture_timetable.exception.BadRequestException;
import com.university.exam_lecture_timetable.exception.ResourceNotFoundException;
import com.university.exam_lecture_timetable.repository.EventAllocationRepository;
import com.university.exam_lecture_timetable.repository.HolidayRepository;
import com.university.exam_lecture_timetable.repository.TimeslotRepository;
import com.university.exam_lecture_timetable.repository.VenueAvailabilityRepository;
import com.university.exam_lecture_timetable.repository.VenueRepository;

class AdminVenueServiceTests {

    private VenueRepository venues;
    private VenueAvailabilityRepository availability;
    private TimeslotRepository slots;
    private EventAllocationRepository allocations;
    private HolidayRepository holidays;

    private AdminVenueService service;

    private static final Long VENUE_ID = 1L;
    private static final Long SLOT_ID = 10L;

    private static final LocalDate DATE
            = LocalDate.of(2035, 1, 10);

    @BeforeEach
    void setUp() {
        venues = mock(VenueRepository.class);
        availability = mock(VenueAvailabilityRepository.class);
        slots = mock(TimeslotRepository.class);
        allocations = mock(EventAllocationRepository.class);
        holidays = mock(HolidayRepository.class);

        service = new AdminVenueService(
                venues,
                availability,
                slots,
                allocations,
                holidays
        );

        VenueEntity venue = mock(VenueEntity.class);

        when(venue.getVenueId()).thenReturn(VENUE_ID);

        when(venues.findById(VENUE_ID))
                .thenReturn(Optional.of(venue));

        TimeslotEntity slot = mock(TimeslotEntity.class);

        when(slot.getTimeslotId()).thenReturn(SLOT_ID);
        when(slot.getStartTime()).thenReturn(LocalTime.of(6, 0));
        when(slot.getEndTime()).thenReturn(LocalTime.of(6, 30));

        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(
                DATE, DATE))
                .thenReturn(List.of(slot));

        when(holidays.findByDateBetween(DATE, DATE))
                .thenReturn(List.of());

        when(availability.findBlockedSlotIdsForDay(
                VENUE_ID, DATE))
                .thenReturn(List.of());

        when(allocations.findBookingsForDay(
                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
                .thenReturn(List.of());
    }

    private EventAllocationRepository.DayBooking booking(
            Long eventId, String moduleCode) {

        var booking = mock(
                EventAllocationRepository.DayBooking.class);

        when(booking.getSlotId()).thenReturn(SLOT_ID);
        when(booking.getEventId()).thenReturn(eventId);
        when(booking.getEventType()).thenReturn("EXAM");
        when(booking.getModuleCode()).thenReturn(moduleCode);
        when(booking.getModuleName()).thenReturn("Test Module");
        when(booking.getTimetableId()).thenReturn(100L);
        when(booking.getVersion()).thenReturn(2);
        when(booking.getTimetableStatus())
                .thenReturn(TimetableStatus.PUBLISHED);

        return booking;
    }

    @Test
    void returnsAvailableSlot() {
        var result = service.day(VENUE_ID, DATE);

        assertEquals(DATE.toString(), result.date());
        assertEquals(1, result.slots().size());
        assertEquals("AVAILABLE", result.slots().get(0).status());
        assertEquals("06:00", result.slots().get(0).start());
        assertEquals("06:30", result.slots().get(0).end());
        assertTrue(result.slots().get(0).events().isEmpty());
    }

    @Test
    void returnsBlockedSlot() {
        when(availability.findBlockedSlotIdsForDay(
                VENUE_ID, DATE))
                .thenReturn(List.of(SLOT_ID));

        var result = service.day(VENUE_ID, DATE);

        assertEquals("BLOCKED", result.slots().get(0).status());
        assertTrue(result.slots().get(0).events().isEmpty());
    }

    @Test
    void returnsBookedSlotWithEventDetails() {

        var eventBooking = booking(101L, "CS2012");

        when(allocations.findBookingsForDay(
                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
                .thenReturn(List.of(eventBooking));

        var result = service.day(VENUE_ID, DATE);
        var slot = result.slots().get(0);

        assertEquals("BOOKED", slot.status());
        assertEquals(1, slot.events().size());

        var event = slot.events().get(0);

        assertEquals(101L, event.eventId());
        assertEquals("CS2012", event.moduleCode());
        assertEquals("Test Module", event.moduleName());
        assertEquals("EXAM", event.eventType());
        assertEquals(100L, event.timetableId());
        assertEquals(2, event.version());
        assertEquals("PUBLISHED", event.timetableStatus());
    }

    @Test
    void returnsMultipleEventsInSameSlot() {

        var firstBooking = booking(101L, "CS2012");
        var secondBooking = booking(102L, "CS2022");

        when(allocations.findBookingsForDay(
                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
                .thenReturn(List.of(
                        firstBooking,
                        secondBooking
                ));

        var result = service.day(VENUE_ID, DATE);
        var slot = result.slots().get(0);

        assertEquals("BOOKED", slot.status());
        assertEquals(2, slot.events().size());

        assertEquals(
                List.of("CS2012", "CS2022"),
                slot.events().stream()
                        .map(event -> event.moduleCode())
                        .toList()
        );
    }

    @Test
    void bookedStatusTakesPriorityOverBlocked() {

        var eventBooking = booking(101L, "CS2012");

        when(availability.findBlockedSlotIdsForDay(
                VENUE_ID, DATE))
                .thenReturn(List.of(SLOT_ID));

        when(allocations.findBookingsForDay(
                VENUE_ID, DATE, TimetableStatus.ARCHIVED))
                .thenReturn(List.of(eventBooking));

        var result = service.day(VENUE_ID, DATE);

        assertEquals("BOOKED", result.slots().get(0).status());
        assertEquals(1, result.slots().get(0).events().size());
    }

    @Test
    void requestsBookingsExcludingArchivedTimetables() {
        var result = service.day(VENUE_ID, DATE);

        verify(allocations).findBookingsForDay(
                VENUE_ID, DATE, TimetableStatus.ARCHIVED);

        assertEquals("AVAILABLE", result.slots().get(0).status());
    }

    @Test
    void returnsHolidayName() {
        HolidayEntity holiday = mock(HolidayEntity.class);

        when(holiday.getName()).thenReturn("University Holiday");

        when(holidays.findByDateBetween(DATE, DATE))
                .thenReturn(List.of(holiday));

        var result = service.day(VENUE_ID, DATE);

        assertEquals("University Holiday", result.holiday());
    }

    @Test
    void returnsNullWhenDateIsNotHoliday() {
        var result = service.day(VENUE_ID, DATE);

        assertNull(result.holiday());
    }

    @Test
    void returnsEmptyListWhenDateHasNoSlots() {
        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(
                DATE, DATE))
                .thenReturn(List.of());

        var result = service.day(VENUE_ID, DATE);

        assertTrue(result.slots().isEmpty());
    }

    @Test
    void rejectsUnknownVenue() {
        when(venues.findById(999L))
                .thenReturn(Optional.empty());

        assertThrows(
                ResourceNotFoundException.class,
                () -> service.day(999L, DATE)
        );
    }

    private TimeslotEntity slotAt(Long id, int hour, int minute) {
        TimeslotEntity slot = mock(TimeslotEntity.class);
        LocalTime start = LocalTime.of(hour, minute);

        when(slot.getTimeslotId()).thenReturn(id);
        when(slot.getDate()).thenReturn(DATE);
        when(slot.getStartTime()).thenReturn(start);
        when(slot.getEndTime()).thenReturn(start.plusMinutes(30));

        return slot;
    }

    private VenueUnavailabilityRequestDto period(
            LocalTime start, LocalTime end) {

        return new VenueUnavailabilityRequestDto(DATE, start, end);
    }

    @Test
    void blockPeriodBlocksOnlySlotsInsideThePeriod() {
        var daySlots = List.of(
                slotAt(1L, 6, 0),
                slotAt(2L, 6, 30),
                slotAt(3L, 7, 0));

        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(DATE, DATE))
                .thenReturn(daySlots);

        service.blockPeriod(VENUE_ID,
                period(LocalTime.of(6, 0), LocalTime.of(7, 0)));

        var saved = ArgumentCaptor.forClass(VenueAvailabilityEntity.class);

        verify(availability, times(2)).saveAndFlush(saved.capture());

        assertEquals(
                List.of(1L, 2L),
                saved.getAllValues().stream()
                        .map(row -> row.getId().getTimeslotId())
                        .toList());

        assertEquals(false, saved.getAllValues().get(0).getIsAvailable());
    }

    @Test
    void blockPeriodRejectsEndBeforeStart() {
        assertThrows(
                BadRequestException.class,
                () -> service.blockPeriod(VENUE_ID,
                        period(LocalTime.of(8, 0), LocalTime.of(7, 0))));

        verify(availability, never()).saveAndFlush(any());
    }

    @Test
    void blockPeriodRejectsPeriodWithoutSlots() {
        var daySlots = List.of(slotAt(1L, 6, 0));

        when(slots.findByDateBetweenOrderByDateAscStartTimeAsc(DATE, DATE))
                .thenReturn(daySlots);

        assertThrows(
                BadRequestException.class,
                () -> service.blockPeriod(VENUE_ID,
                        period(LocalTime.of(9, 0), LocalTime.of(10, 0))));
    }
}