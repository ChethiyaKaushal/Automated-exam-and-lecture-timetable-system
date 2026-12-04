"""The single place where the API calls the solver.
`solve` is the default solver: Gurobi (app/solver_gurobi/). CP-SAT (app/solver/) is chosen per request
with options.solver = "cp-sat"; see get_solve_function. There is no automatic fallback: if Gurobi cannot
run, the admin gets a MODEL_INVALID output that says so.
`run` turns any solver crash into a valid MODEL_INVALID output, so the API always answers.
"""

import importlib.util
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


# Gurobi error numbers with a short, safe reason. Gurobi's own message is never shown,
# because it may contain licence details.
_GUROBI_REASONS = {
    10009: "no valid licence",
    10010: "the model is too large for this licence",
    10022: "the licence server could not be reached",
    10023: "the licence server rejected the job; all sessions may be in use",
}


def _load_gurobi():
    """Imports the Gurobi solver only when it is used, so the service starts without gurobipy."""
    import gurobipy

    from app.solver_gurobi import solve_gurobi
    return solve_gurobi, gurobipy.GurobiError


def _gurobi_unavailable(problem: SolverInput, time_limit_seconds: float, elapsed: float, reason: str) -> SolverOutput:
    return failure(problem, time_limit_seconds, elapsed,
                   f"Gurobi is not available on this server ({reason}). "
                   'Check the Gurobi licence, or generate with solver "cp-sat".')


def gurobi_solve(problem: SolverInput, time_limit_seconds: float) -> SolverOutput:
    """The Gurobi solver; if Gurobi cannot start, a MODEL_INVALID output (no fallback to CP-SAT)."""
    started = time.monotonic()
    try:
        solve_gurobi, gurobi_error = _load_gurobi()
    except ImportError:
        return _gurobi_unavailable(problem, time_limit_seconds, 0.0, "gurobipy is not installed")
    try:
        return solve_gurobi(problem, time_limit_seconds)
    except gurobi_error as error:
        reason = _GUROBI_REASONS.get(error.errno, f"Gurobi error {error.errno}")
        return _gurobi_unavailable(problem, time_limit_seconds, time.monotonic() - started, reason)


SOLVER_NAME = "gurobi"
solve: SolveFunction = gurobi_solve


def get_solve_function(name: str) -> SolveFunction:
    """The solver for options.solver: "gurobi" or "cp-sat"."""
    # Looked up at call time, so tests can replace a solver function.
    return {"gurobi": gurobi_solve, "cp-sat": cp_sat_solve}[name]


def available_solvers() -> list[str]:
    """CP-SAT is always listed; "gurobi" is listed when gurobipy is installed.

    The Gurobi licence is checked only when solving: checking it here would use one of the 2 WLS sessions.
    """
    names = ["cp-sat"]
    if importlib.util.find_spec("gurobipy") is not None:
        names.append("gurobi")
    return names


def run(solve_fn: SolveFunction, problem: SolverInput, time_limit_seconds: float) -> SolverOutput:
    """Call the solver and turn any crash into an INTERNAL_ERROR output, so the API always answers."""
    started = time.monotonic()
    try:
        return solve_fn(problem, time_limit_seconds)
    except Exception as error:  # a solver bug must not crash the service
        return failure(problem, time_limit_seconds, time.monotonic() - started,
                       f"The solver failed: {type(error).__name__}: {error}")