package com.university.exam_lecture_timetable.repository;

import com.university.exam_lecture_timetable.entity.HolidayEntity;
import java.time.LocalDate;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface HolidayRepository extends JpaRepository<HolidayEntity, Long> {

    List<HolidayEntity> findByDateBetween(LocalDate from, LocalDate to);
}
