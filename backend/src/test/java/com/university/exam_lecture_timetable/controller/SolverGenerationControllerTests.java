package com.university.exam_lecture_timetable.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.exception.AuthenticationExceptionHandler;
import com.university.exam_lecture_timetable.exception.GeminiProviderException;
import com.university.exam_lecture_timetable.exception.GlobalExceptionHandler;
import com.university.exam_lecture_timetable.service.AiServiceClient;
import com.university.exam_lecture_timetable.service.AiServiceClient.GenerateResult;
import com.university.exam_lecture_timetable.service.ExamSchedulingInputService;
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService;
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService.SaveResult;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

class SolverGenerationControllerTests {

    private static final String GENERATE = "/api/admin/exam-timetables/7/solver-drafts/generate";
    private static final SolverInput INPUT =
            new SolverInput(7L, List.of(), List.of(), List.of(), List.of(), List.of(), List.of());

    private final ExamSchedulingInputService inputs = mock(ExamSchedulingInputService.class);
    private final AiServiceClient aiService = mock(AiServiceClient.class);
    private final SolverTimetablePersistenceService solverTimetables = mock(SolverTimetablePersistenceService.class);
    private MockMvc mvc;

    @BeforeEach
    void setup() {
        mvc = MockMvcBuilders.standaloneSetup(new SolverGenerationController(inputs, aiService, solverTimetables))
                // Same order as the running app: AuthenticationExceptionHandler is registered first.
                .setControllerAdvice(new AuthenticationExceptionHandler(), new GlobalExceptionHandler()).build();
        when(inputs.loadSolverInput(7L)).thenReturn(INPUT);
    }

    private static SolverOutput output(String status) {
        return new SolverOutput(status, 7L, List.of(), List.of(), List.of());
    }

    @Test
    void savesTheSolverResultAsADraft() throws Exception {
        var output = output("OPTIMAL");
        when(aiService.generate(INPUT, "cp-sat")).thenReturn(new GenerateResult(
                "cp-sat", output, "All 5 exams were scheduled over 2 days without clashes.",
                List.of("check_input: 5 exams", "solve: OPTIMAL in 2.0 s.")));
        when(solverTimetables.save(7L, output, "admin@university.edu")).thenReturn(new SaveResult(42L, 3, List.of()));

        mvc.perform(post(GENERATE).param("solver", "cp-sat").principal(() -> "admin@university.edu"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.timetableId").value(42))
                .andExpect(jsonPath("$.version").value(3))
                .andExpect(jsonPath("$.solverStatus").value("OPTIMAL"))
                .andExpect(jsonPath("$.solver").value("cp-sat"))
                .andExpect(jsonPath("$.explanation").value("All 5 exams were scheduled over 2 days without clashes."))
                .andExpect(jsonPath("$.steps.length()").value(2));
        verify(solverTimetables).save(7L, output, "admin@university.edu");
    }

    @Test
    void noTimetableReturns422WithTheExplanation() throws Exception {
        var output = output("INFEASIBLE");
        when(aiService.generate(INPUT, "gurobi")).thenReturn(new GenerateResult(
                "gurobi", output, "No timetable can satisfy every rule for this exam period. Add exam days.", List.of()));
        when(solverTimetables.save(7L, output, "admin@university.edu"))
                .thenReturn(new SaveResult(null, null, List.of("Solver status INFEASIBLE has no timetable.")));

        mvc.perform(post(GENERATE).principal(() -> "admin@university.edu"))
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.timetableId").doesNotExist())
                .andExpect(jsonPath("$.problems[0]").value("Solver status INFEASIBLE has no timetable."))
                .andExpect(jsonPath("$.solverStatus").value("INFEASIBLE"))
                .andExpect(jsonPath("$.explanation").value("No timetable can satisfy every rule for this exam period. Add exam days."));
    }

    @Test
    void unknownSolverIsRejectedBeforeAnyWork() throws Exception {
        mvc.perform(post(GENERATE).param("solver", "excel").principal(() -> "admin@university.edu"))
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.issues[0].code").value("REVIEW_REQUIRED"))
                .andExpect(jsonPath("$.issues[0].description").value("Choose gurobi or cp-sat as the solver."));
        verifyNoInteractions(aiService, solverTimetables);
    }

    @Test
    void unreachableAiServiceShowsAReadable503AndSavesNothing() throws Exception {
        when(aiService.generate(any(), anyString()))
                .thenThrow(new GeminiProviderException(503, "AI_SERVICE_UNAVAILABLE", "Not running."));

        mvc.perform(post(GENERATE).principal(() -> "admin@university.edu"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.issues[0].code").value("AI_SERVICE_UNAVAILABLE"));
        verify(solverTimetables, never()).save(anyLong(), any(), anyString());
    }
}