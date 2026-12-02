"""CP-SAT exam timetable solver."""

from app.solver.model import SolverContext, build_context, run
from app.solver.build import build_model
from app.solver.extract import extract_assignments
from app.solver.solve import MAX_UNSCHEDULED_RATIO, solve

__all__ = [
    "MAX_UNSCHEDULED_RATIO",
    "SolverContext",
    "build_context",
    "build_model",
    "extract_assignments",
    "run",
    "solve",
]
