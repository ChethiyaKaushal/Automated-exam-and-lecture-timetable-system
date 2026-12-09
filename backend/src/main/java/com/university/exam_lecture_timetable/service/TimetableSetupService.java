package com.university.exam_lecture_timetable.service;

import com.university.exam_lecture_timetable.Mapper.SetupMapper;
import com.university.exam_lecture_timetable.dto.request.CreateSetupRequestDto;
import com.university.exam_lecture_timetable.dto.request.ModuleFilterRequestDto;
import com.university.exam_lecture_timetable.dto.response.AcademicYearResponseDto;
import com.university.exam_lecture_timetable.dto.response.ModuleResponseDto;
import com.university.exam_lecture_timetable.dto.response.SemesterResponseDto;
import com.university.exam_lecture_timetable.entity.ExamRequirementEntity;
import com.university.exam_lecture_timetable.repository.CalendarPeriodRepository;
import com.university.exam_lecture_timetable.repository.EventRequirementRepository;
import com.university.exam_lecture_timetable.repository.ModuleRepository;
import com.university.exam_lecture_timetable.repository.SemesterRepository;
import com.university.exam_lecture_timetable.validation.TimetableSetupValidator;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;

import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
import com.university.exam_lecture_timetable.entity.RequirementType;
import com.university.exam_lecture_timetable.dto.request.SaveRequirementsRequest;
import com.university.exam_lecture_timetable.dto.response.SetupResponse;

@Service
public class TimetableSetupService {
    private final SemesterRepository semesters;
    private final ModuleRepository modules;
    private final CalendarPeriodRepository periods;
    private final EventRequirementRepository requirements;
    private final SetupMapper mapper;
    private final TimetableSetupValidator validator;
    private final ExamTimeslotService examTimeslots;

    public TimetableSetupService(
            SemesterRepository semesters,
            ModuleRepository modules,
            CalendarPeriodRepository periods,
            EventRequirementRepository requirements,
            SetupMapper mapper,
            TimetableSetupValidator validator,
            ExamTimeslotService examTimeslots
            ) {

        this.semesters = semesters;
        this.modules = modules;
        this.periods = periods;
        this.requirements = requirements;
        this.mapper = mapper;
        this.validator = validator;
        this.examTimeslots = examTimeslots;

    }

    // get all semesters
    @Transactional(readOnly = true)
    public List<SemesterResponseDto> semesters() {
        return semesters.findAll().stream().map(mapper::semester).toList();
    }

    // find modules according to selected semesters
    @Transactional(readOnly = true)
    public List<ModuleResponseDto> filter(ModuleFilterRequestDto request) {
        List<Long> semesterIds = validator.validateFilter(request);
        return modules.findByScope(semesterIds).stream().map(mapper::module).toList();
    }

    @Transactional
    public SetupResponse create(CreateSetupRequestDto request) {
        var valid = validator.validateCreate(request);

        CalendarPeriodEntity period = new CalendarPeriodEntity();

        for (Long semesterId : valid.semesterIds()) {
            period.getSemesters().add(semesters.getReferenceById(semesterId));
        }
        period.setPeriodType(valid.eventType());
        period.setStartingDate(request.startingDate());
        period.setEndDate(request.endingDate());
        boolean exam = RequirementType.EXAM.name().equals(valid.eventType());
        if (exam) {
            period.setPeriodName(request.academicYear() + " Exams (" + request.startingDate()
                    + " to " + request.endingDate() + ")");
        }
        CalendarPeriodEntity saved = periods.save(period);
        if (exam) {
            examTimeslots.createFor(saved, request.holidayDates());
        }
        return new SetupResponse(saved.getPeriodId(), valid.eventType());
    }

    @Transactional(readOnly = true)
    public List<AcademicYearResponseDto> getAcademicYears() {
        return semesters.findDistinctAcademicYears()
                .stream()
                .map(mapper::academicYear)
                .toList();
    }

    @Transactional(readOnly = true)
    public List<SemesterResponseDto> getSemestersByAcademicYear(
            String academicYear
    ) {
        return semesters
                .findByAcademicYearOrderBySemesterNameAsc(academicYear)
                .stream()
                .map(mapper::semester)
                .toList();
    }

    @Transactional
    public void saveExamRequirements(SaveRequirementsRequest request) {
        var valid = validator.validateExamRequirements(request);

        // Shared paper groups are numbered 1, 2, ... in the order they were sent.
        Map<Long, Integer> sharedGroupNo = new HashMap<>();
        if (request.sharedExamPairs() != null) {
            for (int i = 0; i < request.sharedExamPairs().size(); i++) {
                for (Long moduleId : request.sharedExamPairs().get(i).moduleIds()) {
                    sharedGroupNo.put(moduleId, i + 1);
                }
            }
        }

        // Requirements saved before for this period (saving again updates them: "Edit requirements").
        Map<String, EventRequirementEntity> saved = new HashMap<>();
        for (Long periodId : new java.util.HashSet<>(valid.periodBySemester().values())) {
            for (var existing : requirements.findByPeriod_PeriodId(periodId)) {
                if (existing.getRequirementType() == RequirementType.EXAM && existing.getExamRequirement() != null) {
                    saved.put(periodId + ":" + existing.getModule().getModuleId(), existing);
                }
            }
        }

        for (var input : request.modules()) {
            var module = valid.eligibleModules().get(input.moduleId());
            Long periodId = valid.periodBySemester().get(module.getSemester().getSemesterId());
            boolean hasExam = Boolean.TRUE.equals(input.hasExam());

            var existing = saved.get(periodId + ":" + input.moduleId());
            if (existing != null) {
                ExamRequirementEntity exam = existing.getExamRequirement();
                exam.setHasExam(hasExam);
                if (hasExam) {
                    exam.setExamDurationMinutes(input.examDurationMinutes());
                    exam.setExamGapDays(input.examGapDays());
                    exam.setRequiredVenueType(input.requiredVenueType());
                    exam.setSharedGroupNo(sharedGroupNo.get(input.moduleId()));
                } else {
                    exam.setSharedGroupNo(null);
                }
                continue;
            }
            if (!hasExam) {
                continue;
            }

            EventRequirementEntity requirement = new EventRequirementEntity();
            requirement.setModule(module);
            requirement.setPeriod(periods.getReferenceById(periodId));
            requirement.setRequirementType(RequirementType.EXAM);

            ExamRequirementEntity exam = new ExamRequirementEntity();
            exam.setRequirement(requirement);
            exam.setHasExam(true);
            exam.setExamDurationMinutes(input.examDurationMinutes());
            exam.setExamGapDays(input.examGapDays());
            exam.setRequiredVenueType(input.requiredVenueType());
            exam.setSharedGroupNo(sharedGroupNo.get(input.moduleId()));
            requirement.setExamRequirement(exam);

            requirements.save(requirement);
        }
    }


}
