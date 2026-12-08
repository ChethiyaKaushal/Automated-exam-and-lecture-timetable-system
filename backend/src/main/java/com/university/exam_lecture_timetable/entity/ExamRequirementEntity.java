package com.university.exam_lecture_timetable.entity;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;


@Entity
@Getter
@Setter
@NoArgsConstructor
@Table(name = "exam_requirement")
public class ExamRequirementEntity {

    @Id
    @Column(name = "requirement_id")
    private Long requirementId;

    @OneToOne(fetch = FetchType.LAZY, optional = false)
    @MapsId
    @JoinColumn(name = "requirement_id", nullable = false)
    private EventRequirementEntity requirement;

    @Column(name = "has_exam", nullable = false)
    private Boolean hasExam = true;

    @Column(name = "exam_duration_minutes", nullable = false)
    private Integer examDurationMinutes;

    @Column(name = "exam_gap_days")
    private Integer examGapDays;

    @Enumerated(EnumType.STRING)
    @Column(name = "required_venue_type")
    private VenueType requiredVenueType;

    // Shared paper: exams of the same period with the same number sit one paper and start together.
    // null = not a shared paper.
    @Column(name = "shared_group_no")
    private Integer sharedGroupNo;

}
