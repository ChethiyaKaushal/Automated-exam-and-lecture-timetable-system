"""Builds the solver context and runs the CP-SAT solver"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ortools.sat.python import cp_model

from app.schemas.solver_input import Slot, SolverInput
from app.schemas.solver_output import Diagnostic, SolveStatus

if TYPE_CHECKING:  # type hint only; venue_constraints imports this module
    from app.solver.venue_constraints import VenueVars

_STATUS = {
    cp_model.OPTIMAL: SolveStatus.OPTIMAL,
    cp_model.FEASIBLE: SolveStatus.FEASIBLE,
    cp_model.INFEASIBLE: SolveStatus.INFEASIBLE,
    cp_model.UNKNOWN: SolveStatus.UNKNOWN,
    cp_model.MODEL_INVALID: SolveStatus.MODEL_INVALID,
}


@dataclass
class SolverContext:
    """Stores the data needed by the solver."""

    data: SolverInput
    model: cp_model.CpModel
    sessions: list[list[Slot]]
    slot_by_id: dict[int, Slot]
    day_index: dict[int, int]
    session_of: dict[int, int]
    exam_vars: dict = field(default_factory=dict)
    venue_vars: "VenueVars | None" = None
    objective_terms: list = field(default_factory=list)
    venue_objective_terms: list = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)


@dataclass
class RunResult:
    """Stores the result returned by the solver."""

    solver: cp_model.CpSolver
    status: SolveStatus
    solve_time_seconds: float
    objective_value: float | None
    best_bound: float | None


def build_context(data: SolverInput) -> SolverContext:
    """Prepares the input data before solving."""

    slots = sorted(data.timeslots, key=lambda slot: (slot.date, slot.start_time))

    sessions: list[list[Slot]] = []
    for slot in slots:
        previous = sessions[-1][-1] if sessions else None
        if previous and previous.date == slot.date and previous.end_time == slot.start_time:
            sessions[-1].append(slot)
        else:
            sessions.append([slot])


    first_date = slots[0].date
    return SolverContext(
        data=data,
        model=cp_model.CpModel(),
        sessions=sessions,
        slot_by_id={slot.timeslot_id: slot for slot in slots},
        day_index={slot.timeslot_id: (slot.date - first_date).days for slot in slots},
        session_of={slot.timeslot_id: index for index, session in enumerate(sessions) for slot in session},
    )


# With venue soft rules, the exam objective gets this share of the time limit and the venue
# objective the rest.
EXAM_OBJECTIVE_TIME_SHARE = 0.6
SOLVED_STATUSES = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


def _solve(model: cp_model.CpModel, seconds: float) -> tuple[cp_model.CpSolver, SolveStatus]:
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(float(seconds), 0.1)
    return solver, _STATUS[solver.solve(model)]


def run(ctx: SolverContext, time_limit_seconds: float) -> RunResult:
    """Runs the solver and returns the result.

    With both exam and venue soft rules the solve is lexicographic, like Gurobi's hierarchical
    objectives: first the exam objective; then, with the exam objective kept at that value, the
    venue objective. The reported objective value and bound are the exam objective's.
    """
    two_phase = bool(ctx.objective_terms) and bool(ctx.venue_objective_terms)
    first_limit = time_limit_seconds * EXAM_OBJECTIVE_TIME_SHARE if two_phase else time_limit_seconds
    solver, status = _solve(ctx.model, first_limit)
    elapsed = solver.wall_time

    has_value = bool(ctx.objective_terms) and status in SOLVED_STATUSES
    objective_value = solver.objective_value if has_value else None
    best_bound = solver.best_objective_bound if has_value else None

    if two_phase and status in SOLVED_STATUSES:
        model = ctx.model
        # Start phase 2 from the phase 1 timetable, and do not let the exam objective get worse.
        model.clear_hints()
        for index in range(len(model.proto.variables)):
            var = model.get_int_var_from_proto_index(index)
            model.add_hint(var, solver.value(var))
        model.add(sum(ctx.objective_terms) <= round(solver.objective_value))
        model.minimize(sum(ctx.venue_objective_terms))
        venue_solver, venue_status = _solve(model, time_limit_seconds - elapsed)
        elapsed += venue_solver.wall_time
        if venue_status in SOLVED_STATUSES:
            solver = venue_solver
            if not (status == SolveStatus.OPTIMAL and venue_status == SolveStatus.OPTIMAL):
                status = SolveStatus.FEASIBLE

    return RunResult(
        solver=solver,
        status=status,
        solve_time_seconds=elapsed,
        objective_value=objective_value,
        best_bound=best_bound,
    )