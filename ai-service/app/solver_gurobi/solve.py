"""Phase 1 with Gurobi: same prechecks, 5% rule, diagnostics and output as app/solver/solve.py."""

from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_input import SolverInput
from app.schemas.solver_output import DiagnosticCode, DiagnosticSource, SolverOutput, SolveStatus
from app.solver.solve import _diagnostic, _failed_ids, _output, _unscheduled, unscheduled_limit
from app.solver_gurobi.build import build_gurobi_model
from app.solver_gurobi.extract import extract_assignments
from app.solver_gurobi.model import GurobiModel, create_env, prepare_context


@dataclass
class GurobiResult:
    """The fields of a run that _output reads (same names as RunResult)."""

    status: SolveStatus
    solve_time_seconds: float
    objective_value: float | None
    best_bound: float | None


def _status(model: gp.Model) -> SolveStatus:
    if model.Status == GRB.OPTIMAL:
        return SolveStatus.OPTIMAL
    if model.SolCount > 0:
        return SolveStatus.FEASIBLE
    if model.Status == GRB.TIME_LIMIT:
        return SolveStatus.UNKNOWN
    if model.Status in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
        return SolveStatus.INFEASIBLE
    return SolveStatus.MODEL_INVALID


def _result(gm: GurobiModel, weighted: bool) -> GurobiResult:
    """Status and stats; the objective is S-a in hierarchical mode, the whole sum when weighted."""
    model = gm.model
    status = _status(model)
    value = bound = None
    if model.SolCount > 0:
        if weighted:
            value, bound = model.ObjVal, model.ObjBound
        else:
            value = gm.soft["a"].getValue()
            # Gurobi gives no bound per objective level; S-a is proven only when everything is optimal.
            bound = value if status == SolveStatus.OPTIMAL else None
    return GurobiResult(status, model.Runtime, value, bound)


def solve_gurobi(data: SolverInput, time_limit_seconds: float, weighted: bool = False) -> SolverOutput:
    """Builds and solves the Gurobi model; same contract as app.solver.solve."""
    # The prechecks run once here; they need no licence, so a request that stops early uses no session.
    ctx = prepare_context(data)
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

    # The WLS licence allows only 2 sessions, so the model and env are always disposed.
    env = create_env()
    gm = None
    try:
        gm = build_gurobi_model(ctx, env, weighted)
        gm.model.Params.TimeLimit = time_limit_seconds
        gm.model.Params.Seed = 0
        gm.model.optimize()
        result = _result(gm, weighted)
        assignments = extract_assignments(gm) if gm.model.SolCount > 0 else []
    finally:
        if gm is not None:
            gm.model.dispose()
        env.dispose()

    if result.status in (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE):
        if not failed:
            return _output(data, result.status, list(ctx.diagnostics), time_limit_seconds, result, assignments)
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
        days = len({slot.date for slot in data.timeslots})
        reason = _diagnostic(
            DiagnosticCode.NO_SOLUTION_FOUND, DiagnosticSource.SOLVER,
            "Not every exam can be scheduled within the given dates and rules; "
            "add more exam days or relax the rules.",
            details={"examCount": exam_count, "availableDays": days},
        )
    elif result.status == SolveStatus.UNKNOWN:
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
