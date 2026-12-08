package com.university.exam_lecture_timetable.repository;

import java.time.LocalDate;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import com.university.exam_lecture_timetable.entity.VenueAvailabilityEntity;
import com.university.exam_lecture_timetable.entity.VenueAvailabilityId;

@Repository
public interface VenueAvailabilityRepository extends JpaRepository<VenueAvailabilityEntity, VenueAvailabilityId> {

    List<VenueAvailabilityEntity> findByIdVenueId(Long venueId);

    List<VenueAvailabilityEntity> findByIdTimeslotId(Long timeslotId);

    List<VenueAvailabilityEntity> findByIdVenueIdAndIsAvailableFalse(Long venueId);

    List<VenueAvailabilityEntity> findByTimeslot_DateBetweenAndIsAvailableFalse(LocalDate from, LocalDate to);

    @Query("""
            select v.timeslot.timeslotId
            from VenueAvailabilityEntity v
            where v.venue.venueId = :venueId
                and v.timeslot.date = :date
                and v.isAvailable = false
            """)
    List<Long> findBlockedSlotIdsForDay(
            @Param("venueId") Long venueId,
            @Param("date") LocalDate date);
}
