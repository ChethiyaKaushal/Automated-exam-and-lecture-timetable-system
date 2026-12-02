"""The single place where the API calls the solver.
`solve` is the CP-SAT solver in app/solver/ (Phase 1).
`run` turns any solver crash into a valid MODEL_INVALID output, so the API always answers.
"""

import time
from collections.abc import Callable

from app.schemas import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticSource,
    SolverInput,
    SolverOutput,
    SolverStats,
    SolveStatus,
)
from app.solver import solve as cp_sat_solve

SolveFunction = Callable[[SolverInput, float], SolverOutput]


def failure(problem: SolverInput, time_limit_seconds: float, elapsed: float, message: str) -> SolverOutput:
    """A contract-valid output for a solver that could not run."""
    return SolverOutput(
        status=SolveStatus.MODEL_INVALID,
        period_id=problem.period_id,
        diagnostics=[Diagnostic(code=DiagnosticCode.INTERNAL_ERROR, source=DiagnosticSource.SOLVER,
                                message=message)],
        stats=SolverStats(solve_time_seconds=elapsed, time_limit_seconds=time_limit_seconds),
    )


SOLVER_NAME = "cp-sat"
solve: SolveFunction = cp_sat_solve


def run(solve_fn: SolveFunction, problem: SolverInput, time_limit_seconds: float) -> SolverOutput:
    """Call the solver and turn any crash into an INTERNAL_ERROR output, so the API always answers."""
    started = time.monotonic()
    try:
        return solve_fn(problem, time_limit_seconds)
    except Exception as error:  # a solver bug must not crash the service
        return failure(problem, time_limit_seconds, time.monotonic() - started,
                       f"The solver failed: {type(error).__name__}: {error}")