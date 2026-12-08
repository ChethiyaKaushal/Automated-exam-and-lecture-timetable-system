package com.university.exam_lecture_timetable.repository;

import com.university.exam_lecture_timetable.entity.TimeslotEntity;
import java.time.LocalDate;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface TimeslotRepository extends JpaRepository<TimeslotEntity, Long> {

    /** All grid slots with a date in [from, to], in time order. */
    List<TimeslotEntity> findByDateBetweenOrderByDateAscStartTimeAsc(LocalDate from, LocalDate to);
}
