"""Phase 1 of the exam solver: build the model, run CP-SAT and turn the result into a SolverOutput."""

import math

from app.schemas.solver_input import SolverInput
from app.schemas.solver_output import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticSource,
    SolverOutput,
    SolverStats,
    SolveStatus,
    UnscheduledExam,
)
from app.solver.build import build_model
from app.solver.extract import extract_assignments
from app.solver.model import SolverContext, run

# At most this share of the exams may be left unscheduled by the precheck.
MAX_UNSCHEDULED_RATIO = 0.05


def unscheduled_limit(exam_count: int) -> int:
    """Largest number of exams that may be unscheduled (150 exams -> 8)."""
    return math.ceil(MAX_UNSCHEDULED_RATIO * exam_count)


# ---------- Helpers ----------


def _failed_ids(ctx: SolverContext) -> list[int]:
    """Requirement ids named in the precheck diagnostics, in order, without repeats."""
    return list(dict.fromkeys(rid for diagnostic in ctx.diagnostics for rid in diagnostic.requirement_ids))


def _diagnostic(
        code: DiagnosticCode,
        source: DiagnosticSource,
        message: str,
        requirement_ids: list[int] | None = None,
        details: dict | None = None
) -> Diagnostic:
    return Diagnostic(
        code=code,
        source=source,
        message=message,
        requirement_ids=requirement_ids or [],
        details=details or {},
    )


def _unscheduled(ctx: SolverContext, failed: list[int]) -> list[UnscheduledExam]:
    """Each failed exam with the message of the first diagnostic that names it."""
    return [
        UnscheduledExam(
            requirement_id=rid,
            message=next(d.message for d in ctx.diagnostics if rid in d.requirement_ids),
        )
        for rid in failed
    ]


def _output(
        data: SolverInput,
        status: SolveStatus,
        diagnostics: list[Diagnostic],
        time_limit_seconds: float,
        result=None,
        assignments=(),
        unscheduled=(),
) -> SolverOutput:
    return SolverOutput(
        status=status,
        period_id=data.period_id,
        assignments=list(assignments),
        unscheduled=list(unscheduled),
        diagnostics=diagnostics,
        stats=SolverStats(
            solve_time_seconds=result.solve_time_seconds if result else 0.0,
            time_limit_seconds=time_limit_seconds,
            objective_value=result.objective_value if result else None,
            best_bound=result.best_bound if result else None,
        ),
    )


# ---------- Solve ----------


def solve(data: SolverInput, time_limit_seconds: float) -> SolverOutput:
    """Builds and solves the model; matches SolveFunction in app/solver_gateway.py."""
    ctx = build_model(data)
    failed = _failed_ids(ctx)
    exam_count = len(data.exams)
    limit = unscheduled_limit(exam_count)

    # Too many exams failed the precheck: the solver is not run.
    if not ctx.exam_vars or len(failed) > limit:
        diagnostics = list(ctx.diagnostics)
        if len(failed) > limit:
            diagnostics.append(_diagnostic(
                DiagnosticCode.NO_SOLUTION_FOUND, DiagnosticSource.SOLVER,
                f"{len(failed)} exams cannot be scheduled, but at most {limit} may be left out.",
                failed,
                {"failedExams": len(failed), "limit": limit, "examCount": exam_count},
            ))
        return _output(data, SolveStatus.INFEASIBLE, diagnostics, time_limit_seconds)

    result = run(ctx, time_limit_seconds)

    if result.status in (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE):
        assignments = extract_assignments(ctx, result.solver)
        if not failed:
            return _output(data, result.status, list(ctx.diagnostics), time_limit_seconds, result, assignments)
        # Agreed rule: exams that failed the precheck are reported as unscheduled.
        partial = _diagnostic(
            DiagnosticCode.PARTIAL_SCHEDULE, DiagnosticSource.PRECHECK,
            f"{len(failed)} of {exam_count} exams could not be scheduled; see unscheduled.",
            failed,
            {"scheduledExams": len(ctx.exam_vars), "unscheduledExams": len(failed), "limit": limit},
        )
        return _output(
            data, result.status, ctx.diagnostics + [partial], time_limit_seconds,
            result, assignments, _unscheduled(ctx, failed),
        )

    if result.status == SolveStatus.INFEASIBLE:
        # Phase 2 will run here.
        days = len({slot.date for slot in data.timeslots})
        reason = _diagnostic(
            DiagnosticCode.NO_SOLUTION_FOUND, DiagnosticSource.SOLVER,
            "Not every exam can be scheduled within the given dates and rules; "
            "add more exam days or relax the rules.",
            details={"examCount": exam_count, "availableDays": days},
        )
    elif result.status == SolveStatus.UNKNOWN:
        # Phase 2 will run here.
        reason = _diagnostic(
            DiagnosticCode.TIME_LIMIT_REACHED, DiagnosticSource.SOLVER,
            f"No timetable was found within {time_limit_seconds} seconds.",
            details={"timeLimitSeconds": time_limit_seconds},
        )
    else:
        reason = _diagnostic(
            DiagnosticCode.INTERNAL_ERROR, DiagnosticSource.SOLVER,
            "The solver model is invalid; this is an internal error.",
        )
    return _output(data, result.status, ctx.diagnostics + [reason], time_limit_seconds, result)
