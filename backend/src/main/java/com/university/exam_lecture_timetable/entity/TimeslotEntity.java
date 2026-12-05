package com.university.exam_lecture_timetable.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.Setter;
import lombok.NoArgsConstructor;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.HashSet;
import java.util.Set;

@Entity
@Getter
@Setter
@NoArgsConstructor
// One shared grid of 30-minute slots (06:00-21:00 every day), not tied to a calendar period.
// A period uses the slots whose date falls inside its date range.
@Table(
        name = "timeslot",
        uniqueConstraints = {
                @UniqueConstraint(
                        name = "uk_timeslot_date_start",
                        columnNames = {"date", "start_time"}
                )
        }
)
public class TimeslotEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "timeslot_id")
    private Long timeslotId;

    @Column(name = "timeslot", nullable = false)
    private String timeslot;

    @Column(name = "start_time")
    private LocalTime startTime;

    @Column(name = "end_time")
    private LocalTime endTime;

    @Column(name = "date", nullable = false)
    private LocalDate date;

    // Timeslot -> EventSlot
    @OneToMany(mappedBy = "timeslot", fetch = FetchType.LAZY)
    private Set<EventSlotEntity> eventSlots = new HashSet<>();

    @PrePersist
    @PreUpdate
    private void validateTimes() {
        if (startTime != null && endTime != null && !endTime.isAfter(startTime)) {
            throw new IllegalStateException("endTime must be after startTime");
        }
    }
}