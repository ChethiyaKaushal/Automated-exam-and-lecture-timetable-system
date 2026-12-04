import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import solver_gateway
from app.main import app, get_solver
from app.schemas import SolverOutput

FIXTURES = Path(__file__).parent / "fixtures"
SMALL_INPUT = json.loads((FIXTURES / "small_input.json").read_text(encoding="utf-8"))
SMALL_OUTPUT = json.loads((FIXTURES / "small_output.json").read_text(encoding="utf-8"))
GENERATE = "/v1/exam-timetables/generate"

client = TestClient(app)


def body(**options) -> dict:
    data = {"input": copy.deepcopy(SMALL_INPUT)}
    if options:
        data["options"] = options
    return data


def use_solver(fn) -> None:
    app.dependency_overrides[get_solver] = lambda: fn


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_health_reports_status():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "UP"
    assert {"solver", "geminiConfigured"} <= data.keys()


def test_health_reports_the_default_solver():
    data = client.get("/health").json()
    assert data["solver"] == "gurobi"
    assert "cp-sat" in data["availableSolvers"]


def test_generate_returns_the_solver_output():
    expected = SolverOutput.model_validate(SMALL_OUTPUT)
    calls = []

    def fake_solver(problem, time_limit):
        calls.append((problem.period_id, time_limit))
        return expected

    use_solver(fake_solver)
    response = client.post(GENERATE, json=body(timeLimitSeconds=5))

    assert response.status_code == 200, response.text
    output = response.json()["output"]
    assert output["status"] == "OPTIMAL"
    assert SolverOutput.model_validate(output) == expected
    assert calls == [(SMALL_INPUT["periodId"], 5.0)]


def test_default_time_limit_comes_from_settings(monkeypatch):
    monkeypatch.setenv("SOLVER_TIME_LIMIT_SECONDS", "42")
    calls = []
    use_solver(lambda problem, time_limit: calls.append(time_limit) or SolverOutput.model_validate(SMALL_OUTPUT))

    client.post(GENERATE, json=body())

    assert calls == [42.0]


def assert_solved(output: dict) -> None:
    assert output["status"] in ("OPTIMAL", "FEASIBLE")
    assert sorted({a["requirementId"] for a in output["assignments"]}) == [101, 102, 103, 104, 105]
    SolverOutput.model_validate(output)


def test_generate_uses_gurobi_by_default():
    pytest.importorskip("gurobipy")
    response = client.post(GENERATE, json=body(timeLimitSeconds=10))

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["solver"] == "gurobi"
    assert_solved(data["output"])


def test_generate_with_the_cp_sat_option():
    response = client.post(GENERATE, json=body(timeLimitSeconds=10, solver="cp-sat"))

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["solver"] == "cp-sat"
    assert_solved(data["output"])


def test_unknown_solver_is_rejected():
    response = client.post(GENERATE, json=body(solver="unknown"))
    assert response.status_code == 422


def forbid_cp_sat(monkeypatch) -> None:
    """No automatic fallback: CP-SAT must not run when Gurobi fails."""
    def cp_sat_called(problem, time_limit):
        raise AssertionError("CP-SAT must not be called")

    monkeypatch.setattr(solver_gateway, "cp_sat_solve", cp_sat_called)


def assert_gurobi_unavailable(output: dict) -> None:
    assert output["status"] == "MODEL_INVALID"
    assert output["assignments"] == []
    diagnostic = output["diagnostics"][0]
    assert diagnostic["code"] == "INTERNAL_ERROR"
    assert "Gurobi is not available" in diagnostic["message"]
    assert "cp-sat" in diagnostic["message"]


def test_gurobi_not_installed_gives_a_reason(monkeypatch):
    def not_installed():
        raise ImportError("No module named 'gurobipy'")

    monkeypatch.setattr(solver_gateway, "_load_gurobi", not_installed)
    forbid_cp_sat(monkeypatch)
    output = client.post(GENERATE, json=body()).json()["output"]

    assert_gurobi_unavailable(output)
    assert "not installed" in output["diagnostics"][0]["message"]


def test_gurobi_licence_error_gives_a_reason(monkeypatch):
    gurobipy = pytest.importorskip("gurobipy")

    def licence_error(problem, time_limit):
        raise gurobipy.GurobiError(10009, "licence 123456 has expired")

    monkeypatch.setattr(solver_gateway, "_load_gurobi", lambda: (licence_error, gurobipy.GurobiError))
    forbid_cp_sat(monkeypatch)
    output = client.post(GENERATE, json=body()).json()["output"]

    assert_gurobi_unavailable(output)
    message = output["diagnostics"][0]["message"]
    assert "no valid licence" in message
    assert "123456" not in message  # Gurobi's own message may contain licence details


def test_solver_crash_becomes_an_internal_error():
    def broken_solver(problem, time_limit):
        raise RuntimeError("boom")

    use_solver(broken_solver)
    output = client.post(GENERATE, json=body()).json()["output"]

    assert output["status"] == "MODEL_INVALID"
    assert "boom" in output["diagnostics"][0]["message"]


def test_invalid_input_is_rejected_before_solving():
    called = []
    use_solver(lambda problem, time_limit: called.append(1))
    data = body()
    data["input"]["exams"][0]["studentCount"] += 1  # no longer matches its groups

    response = client.post(GENERATE, json=data)

    assert response.status_code == 422
    assert called == []


def test_unknown_option_is_rejected():
    response = client.post(GENERATE, json=body(colour="blue"))
    assert response.status_code == 422

"""
What the 12 tests check:

1./health answers UP.
2./health names the default solver "gurobi" and lists the available solvers (always "cp-sat").
3./generate returns exactly what the solver produced.
4.With no time limit in the request, the default comes from settings.
5./generate runs Gurobi by default: the small input gets a valid timetable with all 5 exams.
6.options.solver = "cp-sat" runs the CP-SAT solver and also gets a valid timetable.
7.An unknown solver name is rejected (422).
8.Without gurobipy the admin gets a "Gurobi is not available ... use cp-sat" reason; CP-SAT is not run.
9.A Gurobi licence error gives the same kind of reason, without Gurobi's own (licence) message.
10.A solver crash turns into a readable error instead of breaking the server.
11.Bad input is rejected (422) before the solver runs.
12.Unknown options are rejected.
"""