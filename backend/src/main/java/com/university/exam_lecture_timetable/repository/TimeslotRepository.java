package com.university.exam_lecture_timetable.repository;

import java.time.LocalDate;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import com.university.exam_lecture_timetable.entity.TimeslotEntity;

@Repository
public interface TimeslotRepository extends JpaRepository<TimeslotEntity, Long> {

    List<TimeslotEntity> findByDateBetweenOrderByDateAscStartTimeAsc(
            LocalDate from, LocalDate to);

    @Query("""
            select distinct t.date
            from TimeslotEntity t
            where t.date between :from and :to
            order by t.date
            """)
    List<LocalDate> findAvailableDates(
            @Param("from") LocalDate from,
            @Param("to") LocalDate to);
}
