"""Builds the full Gurobi model: exam rules, venue rules and the objective."""

import gurobipy as gp
from gurobipy import GRB

from app.solver.exam_constraints import _soft_weights
from app.solver.model import SolverContext
from app.solver_gurobi.exam_constraints import add_exam_constraints, add_exam_variables
from app.solver_gurobi.model import GurobiModel
from app.solver_gurobi.venue_constraints import add_venue_constraints, add_venue_variables

# Highest priority first: S-a > S-d > S-b > S-e > S-c > venue soft rules.
PRIORITY = ("a", "d", "b", "e", "c", "venue")


def set_objective(gm: GurobiModel, weighted: bool) -> None:
    """Hierarchical objectives (S-a first, default), or one objective with the CP-SAT weights (benchmarks)."""
    model = gm.model
    model.ModelSense = GRB.MINIMIZE
    keys = [key for key in PRIORITY if key in gm.soft]
    if weighted:
        w = _soft_weights(gm.ctx)
        weights = {"a": w.a, "d": w.d, "b": w.b, "e": w.e, "c": w.c}
        model.setObjective(gp.quicksum(weights[key] * gm.soft[key] for key in keys if key in weights))
        return
    for index, key in enumerate(keys):
        model.setObjectiveN(gm.soft[key], index, priority=len(keys) - index, abstol=0, reltol=0, name=f"S-{key}")


def build_gurobi_model(ctx: SolverContext, env: gp.Env, weighted: bool = False) -> GurobiModel:
    """Exam and venue variables, exam and venue rules, and the objective for a prepared context
    (prepare_context has already run the prechecks)."""
    gm = GurobiModel(ctx=ctx, model=gp.Model(env=env))
    add_exam_variables(gm)
    add_venue_variables(gm)
    add_exam_constraints(gm)
    add_venue_constraints(gm)
    set_objective(gm, weighted)
    return gm
