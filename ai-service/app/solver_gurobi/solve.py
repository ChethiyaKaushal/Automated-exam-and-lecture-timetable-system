"""Phase 1 with Gurobi: same prechecks, 5% rule, diagnostics and output as app/solver/solve.py.

Two stages: the timetable model (exam rules, capacity per timeslot), then one small venue model per
session, in time order. stage_time_limits splits the time limit between the stages;
a hard venue model may run a little past it (SESSION_VENUE_SECONDS).
"""

from dataclasses import dataclass, field

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_input import SolverInput
from app.schemas.solver_output import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticSource,
    SolverOutput,
    SolveStatus,
    VenueAllocation,
)
from app.solver.solve import _diagnostic, _failed_ids, _output, _unscheduled, unscheduled_limit
from app.solver_gurobi.build import build_timetable_model, set_level_time_limits
from app.solver_gurobi.extract import extract_assignments, read_fixed_starts
from app.solver_gurobi.model import GurobiModel, VenueState, create_env, prepare_context
from app.solver_gurobi.venue_constraints import (
    build_session_venue_model,
    extract_venue_allocations,
    record_session,
    session_groups,
    start_venue_state,
)

# Share of the time limit for stage 1 (the timetable); the venue models of the sessions share the rest.
STAGE_ONE_SHARE = 0.85
# Stage-2 seconds reserved per session when the time limit is split.
MIN_SESSION_SECONDS = 0.2
# A session's venue model may always run this long, even past the time limit: stopping it early gives
# needlessly split exams. Most sessions need about 0.1 s and the hardest ones 1 to 2 s.
SESSION_VENUE_SECONDS = 3.0


def stage_time_limits(time_limit_seconds: float, session_count: int) -> tuple[float, float]:
    """(stage-1 seconds, stage-2 seconds), adding up to the time limit. Stage 2 keeps the larger of the
    STAGE_ONE_SHARE rest and MIN_SESSION_SECONDS per session, but never more than half of the limit."""
    reserve = max(time_limit_seconds * (1 - STAGE_ONE_SHARE), session_count * MIN_SESSION_SECONDS)
    reserve = min(reserve, time_limit_seconds / 2)
    return time_limit_seconds - reserve, reserve


@dataclass
class GurobiResult:
    """The fields of a run that _output reads (same names as RunResult)."""

    status: SolveStatus
    solve_time_seconds: float
    objective_value: float | None
    best_bound: float | None


@dataclass
class VenueResult:
    """Stage 2: venues per (rid, part), whether every session model was optimal, and a failure if any."""

    venues: dict[tuple[int, int], list[VenueAllocation]] = field(default_factory=dict)
    all_optimal: bool = True
    runtime: float = 0.0
    failure: Diagnostic | None = None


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


def _session_failure(gm: GurobiModel, parts: list[tuple[int, int]], gurobi_status: int) -> Diagnostic:
    slot = gm.ctx.slot_by_id[gm.fixed_start[parts[0]]]
    return _diagnostic(
        DiagnosticCode.INTERNAL_ERROR, DiagnosticSource.SOLVER,
        f"No venue allocation was found for the session on {slot.date} at {slot.start_time:%H:%M}; "
        "this is an internal error.",
        sorted({rid for rid, _ in parts}),
        {"date": str(slot.date), "startTime": f"{slot.start_time:%H:%M}", "gurobiStatus": gurobi_status},
    )


def _allocate_venues(gm: GurobiModel, env: gp.Env, state: VenueState, seconds: float) -> VenueResult:
    """Stage 2: one venue model per session, in solving order; each gets an equal part of the time left
    (at least SESSION_VENUE_SECONDS). Stops at the first session without a solution."""
    result = VenueResult()
    groups = session_groups(gm)
    for index, (parts, owners_pending) in enumerate(groups):
        sm = build_session_venue_model(gm, env, parts, state, owners_pending)
        try:
            sm.model.Params.TimeLimit = max(SESSION_VENUE_SECONDS, (seconds - result.runtime) / (len(groups) - index))
            sm.model.optimize()
            result.runtime += sm.model.Runtime
            if sm.model.SolCount == 0:
                result.failure = _session_failure(gm, parts, sm.model.Status)
                return result
            result.all_optimal &= sm.model.Status == GRB.OPTIMAL
            for rid, p in parts:
                result.venues[rid, p] = extract_venue_allocations(gm.ctx, sm, rid, p)
            record_session(gm, sm, state)
        finally:
            sm.model.dispose()
    return result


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

    # The WLS licence allows only 2 sessions: one env for both stages, and every model and the env are
    # always disposed.
    env = create_env()
    gm = None
    stage_one_open = False
    assignments = []
    try:
        gm = build_timetable_model(ctx, env, weighted)
        stage_one_open = True
        # len(ctx.sessions) is an upper bound of the sessions stage 2 can have.
        stage_one_limit, _ = stage_time_limits(time_limit_seconds, len(ctx.sessions))
        gm.model.Params.TimeLimit = stage_one_limit
        gm.model.Params.Seed = 0
        if not weighted:
            set_level_time_limits(gm, stage_one_limit)
        gm.model.optimize()
        result = _result(gm, weighted)
        state = None
        if gm.model.SolCount > 0:
            read_fixed_starts(gm)
            state = start_venue_state(gm)
        gm.model.discardMultiobjEnvs()  # the per-level environments go with the model
        gm.model.dispose()
        stage_one_open = False

        if state is not None:
            venues = _allocate_venues(gm, env, state, time_limit_seconds - result.solve_time_seconds)
            result.solve_time_seconds += venues.runtime
            if venues.failure is not None:
                return _output(
                    data, SolveStatus.MODEL_INVALID, ctx.diagnostics + [venues.failure],
                    time_limit_seconds, result,
                )
            if result.status == SolveStatus.OPTIMAL and not venues.all_optimal:
                result.status = SolveStatus.FEASIBLE
            assignments = extract_assignments(gm, venues.venues)
    finally:
        if stage_one_open:
            gm.model.discardMultiobjEnvs()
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
