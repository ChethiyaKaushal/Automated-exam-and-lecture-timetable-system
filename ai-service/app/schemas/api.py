"""HTTP request and response bodies. They wrap the solver contract in solver_input.py and solver_output.py."""

from typing import Literal

from pydantic import Field

from app.schemas.solver_input import CamelModel, SolverInput
from app.schemas.solver_output import SolverOutput


class GenerateOptions(CamelModel):
    # None uses SOLVER_TIME_LIMIT_SECONDS.
    time_limit_seconds: float | None = Field(default=None, gt=0, le=600)
    explain: bool = True
    # Gurobi is the default; CP-SAT can be chosen per request.
    solver: Literal["gurobi", "cp-sat"] = "gurobi"


class GenerateRequest(CamelModel):
    input: SolverInput
    options: GenerateOptions = Field(default_factory=GenerateOptions)


class GenerateResponse(CamelModel):
    # Which solver produced the output: "gurobi" or "cp-sat".
    solver: str
    output: SolverOutput
    # Plain-language summary for the admin, written by the LangGraph workflow (Gemini from ATG-104).
    explanation: str | None = None
    # What each workflow step did, for the admin page and the demo.
    steps: list[str] = Field(default_factory=list)