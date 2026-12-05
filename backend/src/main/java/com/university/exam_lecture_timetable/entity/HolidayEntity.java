package com.university.exam_lecture_timetable.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.LocalDate;

/** One university-wide holiday (Poya day, official holiday or special closure). No timetable uses this date. */
@Entity
@Getter
@Setter
@NoArgsConstructor
@Table(
        name = "holiday",
        uniqueConstraints = @UniqueConstraint(name = "uk_holiday_date", columnNames = "date")
)
public class HolidayEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "holiday_id")
    private Long holidayId;

    @Column(name = "date", nullable = false)
    private LocalDate date;

    @Column(name = "name")
    private String name;

    @Enumerated(EnumType.STRING)
    @Column(name = "source", nullable = false, length = 16)
    private HolidaySource source;

    public HolidayEntity(LocalDate date, String name, HolidaySource source) {
        this.date = date;
        this.name = name;
        this.source = source;
    }
}
