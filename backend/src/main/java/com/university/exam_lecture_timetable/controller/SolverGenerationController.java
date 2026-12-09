package com.university.exam_lecture_timetable.controller;

import com.university.exam_lecture_timetable.Mapper.SolverResultMapper;
import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Issue;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Review;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.exception.ExamTimetableReviewException;
import com.university.exam_lecture_timetable.service.AiServiceClient;
import com.university.exam_lecture_timetable.service.ExamSchedulingInputService;
import com.university.exam_lecture_timetable.service.SolverTimetablePersistenceService;
import com.university.exam_lecture_timetable.validation.ExamTimetableReviewValidator;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Generates an exam timetable with the solver and returns it WITHOUT saving it. The admin looks at the
 * result (and may edit it) on the Result tab, then saves it with "Save as Draft" (POST /{periodId}/drafts,
 * which checks the timetable again before saving).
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
     * 200 with the timetable when the solver found one that matches the database (nothing is saved).
     * 422 when there is no timetable (INFEASIBLE, UNKNOWN, MODEL_INVALID) or it does not match the database;
     * problems then says why. The explanation and workflow steps are returned in both cases.
     */
    @PostMapping("/{periodId}/solver-drafts/generate")
    public ResponseEntity<GeneratedTimetable> generate(
            @PathVariable long periodId, @RequestParam(defaultValue = "gurobi") String solver
    ) {
        if (!SOLVERS.contains(solver)) {
            throw new ExamTimetableReviewException("Choose gurobi or cp-sat as the solver.");
        }
        SolverInput input = inputs.loadSolverInput(periodId);
        var result = aiService.generate(input, solver);
        SolverOutput output = result.output();
        List<String> problems = solverTimetables.check(periodId, output);
        boolean found = output.hasTimetable() && problems.isEmpty();

        List<StartAssignment> assignments = found ? SolverResultMapper.assignments(output) : List.of();
        Review review = found
                ? withUnscheduled(ExamTimetableReviewValidator.closeExams(input,
                        SolverResultMapper.scheduledExams(input, output)), input, output)
                : new Review(false, true, List.of(), List.of());
        var body = new GeneratedTimetable(found, assignments, review, problems, output.status(), result.solver(),
                result.explanation(), result.steps() == null ? List.of() : result.steps());
        return ResponseEntity.status(found ? 200 : 422).body(body);
    }

    /** Exams the solver could not place are shown as warnings, so the admin can place them by hand. */
    private static Review withUnscheduled(Review review, SolverInput input, SolverOutput output) {
        if (output.unscheduled() == null || output.unscheduled().isEmpty()) {
            return review;
        }
        Map<Long, SolverInput.Exam> exams = new HashMap<>();
        input.exams().forEach(exam -> exams.put(exam.requirementId(), exam));
        List<Issue> issues = new ArrayList<>(review.issues());
        for (var unscheduled : output.unscheduled()) {
            var exam = exams.get(unscheduled.requirementId());
            String name = exam == null ? "Exam " + unscheduled.requirementId()
                    : exam.moduleCode() + " " + exam.moduleName() + " (" + exam.curriculum() + ")";
            issues.add(new Issue("WARNING", "MISSING_EXAM", name + " could not be scheduled"
                    + (unscheduled.message() == null ? "." : ": " + unscheduled.message())
                    + " Place it before publishing.", List.of(unscheduled.requirementId())));
        }
        return new Review(review.valid(), review.studentMembershipsComplete(), List.copyOf(issues), review.exams());
    }

    /**
     * found: the timetable can be saved as it is. assignments + review are the Result tab's timetable
     * (the same shape as a draft preview); both are empty when nothing was found.
     */
    public record GeneratedTimetable(
            boolean found, List<StartAssignment> assignments, Review review, List<String> problems,
            String solverStatus, String solver, String explanation, List<String> steps
    ) {}
}
