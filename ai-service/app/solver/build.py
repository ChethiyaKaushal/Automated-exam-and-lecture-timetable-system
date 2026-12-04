"""Builds the full CP-SAT model: exam rules, venue rules and the objective."""

from app.schemas.solver_input import SolverInput
from app.solver.exam_constraints import add_exam_constraints, add_exam_variables, precheck_exams
from app.solver.model import SolverContext, build_context
from app.solver.venue_constraints import add_venue_constraints, add_venue_soft_rules, precheck_venues


def build_model(data: SolverInput) -> SolverContext:
    """Runs each precheck once, then adds all rules and the objective to one model."""
    ctx = build_context(data)
    ctx.diagnostics += precheck_exams(ctx)
    add_exam_variables(ctx)

    venue_problems = precheck_venues(ctx)
    ctx.diagnostics += venue_problems
    # An exam without seats is not scheduled and must not restrict other exams
    # through conflict pairs or shared groups, so it is removed before the exam rules.
    for diagnostic in venue_problems:
        for rid in diagnostic.requirement_ids:
            ctx.exam_vars.pop(rid, None)

    add_exam_constraints(ctx)
    add_venue_constraints(ctx)
    add_venue_soft_rules(ctx)
    if ctx.objective_terms:
        ctx.model.minimize(sum(ctx.objective_terms))
    elif ctx.venue_objective_terms:
        ctx.model.minimize(sum(ctx.venue_objective_terms))
    return ctx
