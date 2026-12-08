package com.university.exam_lecture_timetable.controller;

import com.university.exam_lecture_timetable.exception.ExamTimetableReviewException;
import com.university.exam_lecture_timetable.service.AiServiceClient;
import com.university.exam_lecture_timetable.service.ExamSchedulingInputService;
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService;
import java.security.Principal;
import java.util.List;
import java.util.Set;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * One click from the admin page: build the solver input, run the AI workflow, save the result as a DRAFT.
 * The saved draft is opened with GET /api/admin/exam-timetables/{periodId}/solver-drafts/{timetableId}.
 */
@RestController
@RequestMapping("/api/admin/exam-timetables")
public class SolverGenerationController {

    private static final Set<String> SOLVERS = Set.of("gurobi", "cp-sat");

    private final ExamSchedulingInputService inputs;
    private final AiServiceClient aiService;
    private final SolverTimetablePersistenceService solverTimetables;

    public SolverGenerationController(ExamSchedulingInputService inputs, AiServiceClient aiService,
                                      SolverTimetablePersistenceService solverTimetables) {
        this.inputs = inputs;
        this.aiService = aiService;
        this.solverTimetables = solverTimetables;
    }

    /**
     * 201 with the new draft when the solver found a timetable that matches the database.
     * 422 with the problems when nothing was saved (no timetable, or an output that does not match).
     * The explanation and workflow steps are returned in both cases.
     */
    @PostMapping("/{periodId}/solver-drafts/generate")
    public ResponseEntity<GeneratedDraft> generate(
            @PathVariable long periodId, @RequestParam(defaultValue = "gurobi") String solver, Principal principal
    ) {
        if (!SOLVERS.contains(solver)) {
            throw new ExamTimetableReviewException("Choose gurobi or cp-sat as the solver.");
        }
        var input = inputs.loadSolverInput(periodId);
        var result = aiService.generate(input, solver);
        var saved = solverTimetables.save(periodId, result.output(), principal.getName());
        var body = new GeneratedDraft(saved.timetableId(), saved.version(), saved.problems(),
                result.output().status(), result.solver(), result.explanation(),
                result.steps() == null ? List.of() : result.steps());
        return ResponseEntity.status(saved.saved() ? 201 : 422).body(body);
    }

    /** timetableId and version are null when nothing was saved; problems then says why. */
    public record GeneratedDraft(
            Long timetableId, Integer version, List<String> problems,
            String solverStatus, String solver, String explanation, List<String> steps
    ) {}
}