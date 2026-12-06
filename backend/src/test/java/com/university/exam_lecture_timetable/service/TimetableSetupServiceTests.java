package com.university.exam_lecture_timetable.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.university.exam_lecture_timetable.Mapper.SetupMapper;
import com.university.exam_lecture_timetable.dto.request.SaveRequirementsRequest;
import com.university.exam_lecture_timetable.dto.request.SaveRequirementsRequest.ModuleRequirement;
import com.university.exam_lecture_timetable.dto.request.SaveRequirementsRequest.SharedExamPairRequest;
import com.university.exam_lecture_timetable.entity.CalendarPeriodEntity;
import com.university.exam_lecture_timetable.entity.EventRequirementEntity;
import com.university.exam_lecture_timetable.entity.ModuleEntity;
import com.university.exam_lecture_timetable.entity.SemesterEntity;
import com.university.exam_lecture_timetable.repository.CalendarPeriodRepository;
import com.university.exam_lecture_timetable.repository.EventRequirementRepository;
import com.university.exam_lecture_timetable.repository.ModuleRepository;
import com.university.exam_lecture_timetable.repository.SemesterRepository;
import com.university.exam_lecture_timetable.validation.TimetableSetupValidator;
import com.university.exam_lecture_timetable.validation.TimetableSetupValidator.ValidatedRequirements;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

class TimetableSetupServiceTests {

    private final CalendarPeriodRepository periods = mock(CalendarPeriodRepository.class);
    private final EventRequirementRepository requirements = mock(EventRequirementRepository.class);
    private final TimetableSetupValidator validator = mock(TimetableSetupValidator.class);
    private final TimetableSetupService service = new TimetableSetupService(
            mock(SemesterRepository.class), mock(ModuleRepository.class), periods, requirements,
            mock(SetupMapper.class), validator, mock(ExamTimeslotService.class));

    @Test
    void savesSharedPaperGroupNumbersOnTheExams() {
        var semester = new SemesterEntity();
        semester.setSemesterId(1L);
        Map<Long, ModuleEntity> eligible = new HashMap<>();
        for (long id = 20; id <= 23; id++) {
            var module = new ModuleEntity();
            module.setModuleId(id);
            module.setSemester(semester);
            eligible.put(id, module);
        }
        when(validator.validateExamRequirements(any())).thenReturn(new ValidatedRequirements(eligible, Map.of(1L, 10L)));
        when(periods.getReferenceById(10L)).thenReturn(new CalendarPeriodEntity());

        service.saveExamRequirements(new SaveRequirementsRequest(
                List.of(10L),
                List.of(
                        new ModuleRequirement(20L, true, 180, null, null),
                        new ModuleRequirement(21L, true, 120, null, null),
                        new ModuleRequirement(22L, true, 120, null, null),
                        new ModuleRequirement(23L, true, 120, null, null)),
                List.of(new SharedExamPairRequest(List.of(20L, 21L)), new SharedExamPairRequest(List.of(22L, 23L)))));

        ArgumentCaptor<EventRequirementEntity> saved = ArgumentCaptor.forClass(EventRequirementEntity.class);
        verify(requirements, times(4)).save(saved.capture());
        Map<Long, Integer> groupByModule = new HashMap<>();
        saved.getAllValues().forEach(r ->
                groupByModule.put(r.getModule().getModuleId(), r.getExamRequirement().getSharedGroupNo()));
        assertEquals(Map.of(20L, 1, 21L, 1, 22L, 2, 23L, 2), groupByModule);
    }

    @Test
    void examsWithoutASharedPaperHaveNoGroupNumber() {
        var semester = new SemesterEntity();
        semester.setSemesterId(1L);
        var module = new ModuleEntity();
        module.setModuleId(20L);
        module.setSemester(semester);
        when(validator.validateExamRequirements(any()))
                .thenReturn(new ValidatedRequirements(Map.of(20L, module), Map.of(1L, 10L)));
        when(periods.getReferenceById(10L)).thenReturn(new CalendarPeriodEntity());

        service.saveExamRequirements(new SaveRequirementsRequest(
                List.of(10L), List.of(new ModuleRequirement(20L, true, 180, null, null)), null));

        ArgumentCaptor<EventRequirementEntity> saved = ArgumentCaptor.forClass(EventRequirementEntity.class);
        verify(requirements).save(saved.capture());
        assertNull(saved.getValue().getExamRequirement().getSharedGroupNo());
    }

    private static <T> T any() {
        return org.mockito.ArgumentMatchers.any();
    }
}
