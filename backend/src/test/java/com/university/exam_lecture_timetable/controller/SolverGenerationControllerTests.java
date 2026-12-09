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
import com.university.exam_lecture_timetable.entity.VenueType;
import com.university.exam_lecture_timetable.exception.AuthenticationExceptionHandler;
import com.university.exam_lecture_timetable.exception.GeminiProviderException;
import com.university.exam_lecture_timetable.exception.GlobalExceptionHandler;
import com.university.exam_lecture_timetable.service.AiServiceClient;
import com.university.exam_lecture_timetable.service.AiServiceClient.GenerateResult;
import com.university.exam_lecture_timetable.service.ExamSchedulingInputService;
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService;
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
    void returnsTheSolverResultWithoutSavingIt() throws Exception {
        var exam = new SolverInput.Exam(101L, 1L, "CE1101", "Basic Concepts", "C-23", 2L, 1L, 180, 0, null, 40,
                List.of(new SolverInput.Group(1001L, 40)));
        var venue = new SolverInput.Venue(10L, "LT1", VenueType.LECTURE_THEATRE, 80, 1, List.of());
        var input = new SolverInput(8L, List.of(exam), List.of(), List.of(venue), List.of(), List.of(), List.of());
        var output = new SolverOutput("OPTIMAL", 8L, List.of(new SolverOutput.Assignment(101L, null, 40,
                "2027-01-04", "09:00:00", "12:00:00", 202701040900L, List.of(202701040900L, 202701040930L),
                List.of(new SolverOutput.VenueAllocation(10L, 40, List.of(new SolverOutput.GroupAllocation(1001L, 40)))))),
                List.of(), List.of());
        when(inputs.loadSolverInput(8L)).thenReturn(input);
        when(aiService.generate(input, "cp-sat")).thenReturn(new GenerateResult(
                "cp-sat", output, "All 1 exams were scheduled over 1 days without clashes.",
                List.of("check_input: 1 exams", "solve: OPTIMAL in 2.0 s.")));
        when(solverTimetables.check(8L, output)).thenReturn(List.of());

        mvc.perform(post("/api/admin/exam-timetables/8/solver-drafts/generate").param("solver", "cp-sat"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.found").value(true))
                .andExpect(jsonPath("$.assignments[0].requirementId").value(101))
                .andExpect(jsonPath("$.assignments[0].venues[0].allocatedCount").value(40))
                .andExpect(jsonPath("$.review.valid").value(true))
                .andExpect(jsonPath("$.review.exams[0].moduleCode").value("CE1101"))
                .andExpect(jsonPath("$.review.exams[0].startTime").value("09:00"))
                .andExpect(jsonPath("$.review.exams[0].venues[0].venueName").value("LT1"))
                .andExpect(jsonPath("$.solverStatus").value("OPTIMAL"))
                .andExpect(jsonPath("$.solver").value("cp-sat"))
                .andExpect(jsonPath("$.explanation").value("All 1 exams were scheduled over 1 days without clashes."))
                .andExpect(jsonPath("$.steps.length()").value(2));
        verify(solverTimetables, never()).save(anyLong(), any(), anyString());
    }

    @Test
    void noTimetableReturns422WithTheExplanation() throws Exception {
        var output = output("INFEASIBLE");
        when(aiService.generate(INPUT, "gurobi")).thenReturn(new GenerateResult(
                "gurobi", output, "No timetable can satisfy every rule for this exam period. Add exam days.", List.of()));
        when(solverTimetables.check(7L, output))
                .thenReturn(List.of("The solver returned INFEASIBLE, so there is no timetable to save."));

        mvc.perform(post(GENERATE))
                .andExpect(status().is(422))
                .andExpect(jsonPath("$.found").value(false))
                .andExpect(jsonPath("$.assignments").isEmpty())
                .andExpect(jsonPath("$.problems[0]").value("The solver returned INFEASIBLE, so there is no timetable to save."))
                .andExpect(jsonPath("$.solverStatus").value("INFEASIBLE"))
                .andExpect(jsonPath("$.explanation").value("No timetable can satisfy every rule for this exam period. Add exam days."));
        verify(solverTimetables, never()).save(anyLong(), any(), anyString());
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