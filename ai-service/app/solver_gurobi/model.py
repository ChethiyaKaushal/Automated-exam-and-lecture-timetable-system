"""Builds the Gurobi context: licence environment, prepared data and the models' variables.

The solve has two stages: a timetable model (GurobiModel: exam rules and total capacity per slot), then one
small venue model per session (SessionVenueModel). The CP-SAT side prepares the data (prechecks, valid
starts, covered slots, split parts); its CP variables are only a blueprint and are never solved here.
Notation: s = start slot id, t = timeslot id, d = ctx.day_index value, v = venue id.
"""

from dataclasses import dataclass, field

import gurobipy as gp

from app.config import load_settings
from app.schemas.solver_input import SolverInput
from app.solver.exam_constraints import add_exam_variables as add_blueprint_variables
from app.solver.exam_constraints import precheck_exams
from app.solver.model import SolverContext, build_context
from app.solver.venue_constraints import precheck_venues


def create_env() -> gp.Env:
    """A started Gurobi environment: WLS values from the settings if all are set, else gurobi.lic."""
    settings = load_settings()
    params: dict = {"OutputFlag": 0}
    if settings.gurobi_wls_configured:
        # The value itself is never put in a message.
        if not settings.gurobi_license_id.isdigit():
            raise ValueError("GUROBI_LICENSE_ID must be a number.")
        params.update(
            WLSACCESSID=settings.gurobi_wls_access_id,
            WLSSECRET=settings.gurobi_wls_secret,
            LICENSEID=int(settings.gurobi_license_id),
        )
    return gp.Env(params=params)


def prepare_context(data: SolverInput) -> SolverContext:
    """Prechecks and blueprint exactly like app/solver/build.py, without CP-SAT constraints or objective."""
    ctx = build_context(data)
    ctx.diagnostics += precheck_exams(ctx)
    add_blueprint_variables(ctx)
    venue_problems = precheck_venues(ctx)
    ctx.diagnostics += venue_problems
    for diagnostic in venue_problems:
        for rid in diagnostic.requirement_ids:
            ctx.exam_vars.pop(rid, None)
    return ctx


@dataclass
class GurobiModel:
    """The Gurobi model and its variables."""

    ctx: SolverContext
    model: gp.Model
    # (rid, part, s) -> 1 if the part starts at slot s
    x: dict[tuple[int, int, int], gp.Var] = field(default_factory=dict)
    # (rid, d) -> 1 if the exam (part 1) is on day d;  rid -> days it can be on
    day: dict[tuple[int, int], gp.LinExpr] = field(default_factory=dict)
    days_of: dict[int, list[int]] = field(default_factory=dict)
    # (rid, session) -> number of parts in that session;  rid -> sessions it can use
    session: dict[tuple[int, int], gp.LinExpr] = field(default_factory=dict)
    sessions_of: dict[int, list[int]] = field(default_factory=dict)
    # rid -> venue ids the exam may use
    allowed: dict[int, list[int]] = field(default_factory=dict)
    # (owner, v) -> 1 if the fixed-venue exam may use v;  (v, d) -> 1 if v is kept for fixed-venue exams on d
    reserve: dict[tuple[int, int], gp.Var] = field(default_factory=dict)
    reserved_day: dict[tuple[int, int], gp.Var] = field(default_factory=dict)
    # (rid, part) -> start slot chosen in stage 1
    fixed_start: dict[tuple[int, int], int] = field(default_factory=dict)
    # soft rule ("a", "d", "b", "e", "c") -> its penalty expression
    soft: dict[str, gp.LinExpr] = field(default_factory=dict)


@dataclass
class SessionVenueModel:
    """Stage 2: the venue model of one session, for parts whose start is already fixed."""

    model: gp.Model
    # (rid, part) of the parts in this session
    parts: list[tuple[int, int]]
    # (rid, part) -> venue ids the part may use in this session
    allowed: dict[tuple[int, int], list[int]] = field(default_factory=dict)
    # (rid, part, v) -> venue used / students in the venue
    use: dict[tuple[int, int, int], gp.Var] = field(default_factory=dict)
    alloc: dict[tuple[int, int, int], gp.Var] = field(default_factory=dict)
    # (rid, part, group_id, v) -> students of the group in the venue
    group_alloc: dict[tuple[int, int, int, int], gp.Var] = field(default_factory=dict)


@dataclass
class VenueState:
    """What earlier session models decided; stage 2 solves the sessions in time order."""

    # d -> fixed venues stage 1 kept for fixed-venue exams on that day
    reserved: dict[int, set[int]] = field(default_factory=dict)
    # d -> fixed venues that fixed-venue exams use on that day (V-4: untyped exams avoid them)
    used_by_owners: dict[int, set[int]] = field(default_factory=dict)
    # group_id -> venues the group used in earlier sessions (VS-5)
    group_history: dict[int, set[int]] = field(default_factory=dict)
    # group_id -> parts (rid, part) of the group not yet seated (VS-5 look-ahead)
    group_parts: dict[int, set[tuple[int, int]]] = field(default_factory=dict)
    # (rid, group_id) -> students of the group not yet seated (a split exam seats them over two parts)
    group_left: dict[tuple[int, int], int] = field(default_factory=dict)
    # rid -> parts not yet seated
    parts_left: dict[int, int] = field(default_factory=dict)
