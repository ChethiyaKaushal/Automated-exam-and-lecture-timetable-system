"""FastAPI entry point for the AI scheduling service."""

from fastapi import Depends, FastAPI

from app import solver_gateway
from app.config import Settings, load_settings
from app.schemas.api import GenerateRequest, GenerateResponse
from app.workflow import run_workflow
from app.workflow.explainer import Explainer, gemini_explainer

app = FastAPI(title="Timetable AI service", version="0.1.0")


def get_settings() -> Settings:
    return load_settings()


def get_solver() -> solver_gateway.SolveFunction:
    return solver_gateway.solve

def get_explainer(settings: Settings = Depends(get_settings)) -> Explainer | None:
    # None without GEMINI_API_KEY: the workflow then writes its fixed explanation.
    return gemini_explainer(settings)

@app.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    return {
        "status": "UP",
        "solver": solver_gateway.SOLVER_NAME,
        # "gurobi" is listed when gurobipy is installed; the licence is checked only when solving,
        # because checking it here would use one of the 2 WLS sessions.
        "availableSolvers": solver_gateway.available_solvers(),
        "geminiConfigured": settings.gemini_configured,
    }


# Plain `def`: FastAPI runs it in a worker thread, so a long solve does not block /health.
@app.post("/v1/exam-timetables/generate", response_model=GenerateResponse, response_model_by_alias=True)
def generate(
        request: GenerateRequest,
        settings: Settings = Depends(get_settings),
        solve: solver_gateway.SolveFunction = Depends(get_solver),
        explainer: Explainer | None = Depends(get_explainer),
) -> GenerateResponse:
    time_limit = request.options.time_limit_seconds or settings.solver_time_limit_seconds
    name = request.options.solver
    # The default solver comes from the get_solver dependency, so tests can replace it.
    solve_fn = solve if name == solver_gateway.SOLVER_NAME else solver_gateway.get_solve_function(name)
    # Gemini is only asked when the caller wants an explanation.
    result = run_workflow(request.input, solve_fn, time_limit, explainer if request.options.explain else None)
    return GenerateResponse(
        solver=name,
        output=result.output,
        explanation=result.explanation if request.options.explain else None,
        steps=result.steps,
    )