package com.university.exam_lecture_timetable.repository;

import java.time.LocalDate;
import java.util.Collection;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import com.university.exam_lecture_timetable.entity.EventAllocationEntity;
import com.university.exam_lecture_timetable.entity.TimetableStatus;

@Repository
public interface EventAllocationRepository extends JpaRepository<EventAllocationEntity, Long> {

    List<EventAllocationEntity> findByEvent_EventId(Long eventId);

    List<EventAllocationEntity> findByVenue_VenueId(Long venueId);

    boolean existsByEvent_EventIdAndVenue_VenueId(Long eventId, Long venueId);

    /**
     * Gets already booked venues and timeslots within the given date range.
     * Ignores archived timetables and current scheduling requirements.
     */
    @Query("""
            select distinct a.venue.venueId as venueId, s.timeslot.timeslotId as timeslotId
            from EventAllocationEntity a
            join a.event e
            join e.eventSlots s
            join e.timetable t
            where s.timeslot.date between :from and :to
                and t.status <> :ignoredStatus
                and e.requirement.requirementId not in :scheduledRequirementIds
            """)
    List<BookedSlot> findBookedSlots(
            @Param("from") LocalDate from,
            @Param("to") LocalDate to,
            @Param("scheduledRequirementIds") Collection<Long> scheduledRequirementIds,
            @Param("ignoredStatus") TimetableStatus ignoredStatus);

    interface BookedSlot {

        Long getVenueId();

        Long getTimeslotId();
    }

    @Query("""
            select distinct
                s.timeslot.timeslotId as slotId,
                e.eventId as eventId,
                e.eventType as eventType,
                m.moduleCode as moduleCode,
                m.moduleName as moduleName,
                t.timetableId as timetableId,
                t.versionNum as version,
                t.status as timetableStatus
            from EventAllocationEntity a
            join a.event e
            join e.eventSlots s
            join e.requirement r
            join r.module m
            join e.timetable t
            where a.venue.venueId = :venueId
                and s.timeslot.date = :date
                and t.status <> :ignoredStatus
            order by s.timeslot.timeslotId, e.eventId
            """)
    List<DayBooking> findBookingsForDay(
            @Param("venueId") Long venueId,
            @Param("date") LocalDate date,
            @Param("ignoredStatus") TimetableStatus ignoredStatus);

    interface DayBooking {

        Long getSlotId();

        Long getEventId();

        String getEventType();

        String getModuleCode();

        String getModuleName();

        Long getTimetableId();

        Integer getVersion();

        TimetableStatus getTimetableStatus();
    }
}
