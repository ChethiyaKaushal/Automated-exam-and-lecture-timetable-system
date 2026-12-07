"""Builds the stage-1 Gurobi model: exam rules, total capacity per timeslot and the objective.

The venues themselves are allocated afterwards, one small model per session (venue_constraints.py).
"""

import gurobipy as gp
from gurobipy import GRB

from app.solver.exam_constraints import _soft_weights
from app.solver.model import SolverContext
from app.solver_gurobi.exam_constraints import add_exam_constraints, add_exam_variables
from app.solver_gurobi.model import GurobiModel
from app.solver_gurobi.venue_constraints import add_session_capacity

# Highest priority first: S-a > S-d > S-b > S-e > S-c.
PRIORITY = ("a", "d", "b", "e", "c")

# Share of the stage-1 time limit for each level, in PRIORITY order (sum 1.0). A level that finishes early
# leaves its time to the next levels, because the overall TimeLimit still caps the whole solve.
LEVEL_TIME_SHARES = {"a": 0.35, "d": 0.05, "b": 0.30, "e": 0.20, "c": 0.10}


def set_objective(gm: GurobiModel, weighted: bool) -> None:
    """Hierarchical objectives (S-a first, default), or one objective with the CP-SAT weights (benchmarks)."""
    model = gm.model
    model.ModelSense = GRB.MINIMIZE
    keys = [key for key in PRIORITY if key in gm.soft]
    if weighted:
        w = _soft_weights(gm.ctx)
        weights = {"a": w.a, "d": w.d, "b": w.b, "e": w.e, "c": w.c}
        model.setObjective(gp.quicksum(weights[key] * gm.soft[key] for key in keys))
        return
    for index, key in enumerate(keys):
        model.setObjectiveN(gm.soft[key], index, priority=len(keys) - index, abstol=0, reltol=0, name=f"S-{key}")


def set_level_time_limits(gm: GurobiModel, total_seconds: float) -> None:
    """Gives every hierarchical objective level its own share of the time limit.

    With one overall TimeLimit the first levels can use all the time, so the last levels never start.
    A TimeLimit per level makes every level run. Shares of levels that are present are renormalised to
    sum to 1.0; a level without a share gets an equal part of what is left.
    Does nothing for the weighted objective.
    """
    model = gm.model
    model.update()
    if model.NumObj <= 1:
        return
    keys = [key for key in PRIORITY if key in gm.soft]
    shares = {key: LEVEL_TIME_SHARES[key] for key in keys if key in LEVEL_TIME_SHARES}
    missing = [key for key in keys if key not in shares]
    if missing:
        left = max(0.0, 1.0 - sum(shares.values()))
        for key in missing:
            shares[key] = left / len(missing) if left > 0 else 1.0 / len(keys)
    scale = sum(shares.values())
    for index, key in enumerate(keys):
        seconds = max(1.0, shares[key] / scale * total_seconds)
        model.getMultiobjEnv(index).setParam("TimeLimit", seconds)


def build_timetable_model(ctx: SolverContext, env: gp.Env, weighted: bool = False) -> GurobiModel:
    """Stage 1 for a prepared context (prepare_context has already run the prechecks): exam variables,
    exam rules, capacity per timeslot (with the V-4 reservation) and the objective."""
    gm = GurobiModel(ctx=ctx, model=gp.Model(env=env))
    add_exam_variables(gm)
    add_exam_constraints(gm)
    add_session_capacity(gm)
    set_objective(gm, weighted)
    return gm
