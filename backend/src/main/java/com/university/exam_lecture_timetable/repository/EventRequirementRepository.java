package com.university.exam_lecture_timetable.repository;

import com.university.exam_lecture_timetable.entity.EventRequirementEntity;

import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

@Repository
public interface EventRequirementRepository extends JpaRepository<EventRequirementEntity, Long> {

    List<EventRequirementEntity> findByModule_ModuleId(Long moduleId);

    List<EventRequirementEntity> findByPeriod_PeriodId(Long periodId);

    /** True when the period has a saved timetable (draft or published) with events. */
    @Query("""
            select count(event) > 0 from EventEntity event
            where event.requirement.period.periodId = :periodId
                and event.timetable.status <> com.university.exam_lecture_timetable.entity.TimetableStatus.ARCHIVED
            """)
    boolean hasSavedTimetable(@Param("periodId") Long periodId);
}
