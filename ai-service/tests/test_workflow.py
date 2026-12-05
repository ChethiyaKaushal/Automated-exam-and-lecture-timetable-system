import copy
import json
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.tools import BaseTool

from app.main import app, get_solver
from app.schemas import SolverInput, SolverOutput
from app.workflow import run_workflow
from app.workflow.tools import ToolContext, build_tools, check_timetable

FIXTURES = Path(__file__).parent / "fixtures"
SMALL_INPUT = json.loads((FIXTURES / "small_input.json").read_text(encoding="utf-8"))
SMALL_OUTPUT = json.loads((FIXTURES / "small_output.json").read_text(encoding="utf-8"))
PROBLEM = SolverInput.model_validate(SMALL_INPUT)


def output(**changes) -> SolverOutput:
    data = copy.deepcopy(SMALL_OUTPUT)
    data.update(changes)
    return SolverOutput.model_validate(data)


def assignment(data: dict, requirement_id: int) -> dict:
    return next(a for a in data["assignments"] if a["requirementId"] == requirement_id)


def fixed(result: SolverOutput):
    return lambda problem, time_limit: result


def step_names(steps: list[str]) -> list[str]:
    return [step.split(":")[0] for step in steps]


def infeasible() -> SolverOutput:
    return SolverOutput.model_validate({
        "status": "INFEASIBLE", "periodId": 1,
        "diagnostics": [{"code": "CAPACITY_TOO_SMALL", "source": "PRECHECK",
                         "message": "CE2201 needs 300 seats but only 290 are free in any slot.",
                         "requirementIds": [105]}],
        "stats": {"solveTimeSeconds": 0.0, "timeLimitSeconds": 60.0},
    })


# ---------- tools ----------

def test_checker_accepts_the_sample_timetable():
    assert check_timetable(PROBLEM, output()) == []


def test_checker_finds_a_different_day_clash():
    data = copy.deepcopy(SMALL_OUTPUT)
    moved = assignment(data, 105)  # shares PROPER students with 101, which is on 2026-12-01
    moved.update(date="2026-12-01", startTime="13:30", endTime="16:30",
                 startTimeslotId=7, timeslotIds=[7, 8, 9, 10, 11, 12])
    moved["venues"] = [{"venueId": 4, "allocatedCount": 140, "groups": [{"groupId": 51, "allocatedCount": 140}]},
                       {"venueId": 2, "allocatedCount": 160, "groups": [{"groupId": 51, "allocatedCount": 160}]}]

    issues = check_timetable(PROBLEM, SolverOutput.model_validate(data))

    assert any("must be on different days" in issue for issue in issues)
    assert any(issue.startswith("AUD has 460 students but 300 seats") for issue in issues)  # 102 already uses AUD


def test_checker_finds_unseated_students_and_wrong_venue_type():
    data = copy.deepcopy(SMALL_OUTPUT)
    exam = assignment(data, 104)  # needs its fixed COMPUTER_CENTER venue 5
    exam["studentCount"] = 100
    exam["venues"] = [{"venueId": 4, "allocatedCount": 100, "groups": [{"groupId": 41, "allocatedCount": 100}]}]

    issues = check_timetable(PROBLEM, SolverOutput.model_validate(data))

    assert any("has 100 of 110 students seated" in issue for issue in issues)
    assert any("needs a COMPUTER_CENTER" in issue for issue in issues)
    assert any("fixed venues" in issue for issue in issues)


def test_tools_are_langchain_tools():
    tools = build_tools(ToolContext(problem=PROBLEM, solve_fn=fixed(output())))

    assert set(tools) == {"solve_timetable", "check_latest_timetable", "explain_solver_problems"}
    assert all(isinstance(t, BaseTool) for t in tools.values())
    assert tools["solve_timetable"].invoke({"time_limit_seconds": 5}).status.value == "OPTIMAL"
    assert tools["check_latest_timetable"].invoke({}) == []


# ---------- workflow paths ----------

def test_solved_path_verifies_and_explains():
    result = run_workflow(PROBLEM, fixed(output()), 60)

    assert result.output.status.value == "OPTIMAL"
    assert step_names(result.steps) == ["check_input", "solve", "verify", "explain"]
    assert result.explanation == "All 5 exams were scheduled over 2 days without clashes."


def test_infeasible_path_diagnoses_with_advice():
    result = run_workflow(PROBLEM, fixed(infeasible()), 60)

    assert step_names(result.steps) == ["check_input", "solve", "diagnose", "explain"]
    assert result.explanation.startswith("No timetable can satisfy every rule")
    assert "CE2201 needs 300 seats" in result.explanation
    assert "(Exams: CE2201.)" in result.explanation
    assert "Add a larger venue" in result.explanation


def test_partial_schedule_reports_missing_exams():
    data = copy.deepcopy(SMALL_OUTPUT)
    data["status"] = "FEASIBLE"
    data["assignments"] = [a for a in data["assignments"] if a["requirementId"] != 105]
    data["unscheduled"] = [{"requirementId": 105, "message": "CE2201 could not be placed within the given dates."}]
    data["diagnostics"] = [{"code": "PARTIAL_SCHEDULE", "source": "SOLVER",
                            "message": "1 exam could not be placed.", "requirementIds": [105]}]

    result = run_workflow(PROBLEM, fixed(SolverOutput.model_validate(data)), 60)

    assert step_names(result.steps) == ["check_input", "solve", "verify", "diagnose", "explain"]
    assert result.explanation.startswith("4 of 5 exams were scheduled.")
    assert "could not be placed within the given dates" in result.explanation


def test_unsafe_result_is_rejected():
    data = copy.deepcopy(SMALL_OUTPUT)
    assignment(data, 103)["startTimeslotId"] = 8  # shared paper with 102 must start together
    assignment(data, 103).update(startTime="14:00", endTime="17:00", timeslotIds=[8, 9, 10, 11, 12, 13])

    result = run_workflow(PROBLEM, fixed(SolverOutput.model_validate(data)), 60)

    assert result.output.status.value == "MODEL_INVALID"
    assert result.output.assignments == []
    assert "failed the safety check" in result.explanation
    assert step_names(result.steps) == ["check_input", "solve", "verify", "diagnose", "explain"]


def test_solver_crash_is_explained():
    def broken(problem, time_limit):
        raise RuntimeError("boom")

    result = run_workflow(PROBLEM, broken, 60)

    assert result.output.status.value == "MODEL_INVALID"
    assert "boom" in result.explanation
    assert "Generate with the Java engine" in result.explanation


# ---------- API ----------

def test_generate_returns_explanation_and_steps():
    app.dependency_overrides[get_solver] = lambda: fixed(output())
    try:
        body = TestClient(app).post("/v1/exam-timetables/generate", json={"input": SMALL_INPUT}).json()
    finally:
        app.dependency_overrides.clear()

    assert body["output"]["status"] == "OPTIMAL"
    assert body["explanation"] == "All 5 exams were scheduled over 2 days without clashes."
    assert [s.split(":")[0] for s in body["steps"]] == ["check_input", "solve", "verify", "explain"]


def test_explanation_can_be_turned_off():
    # CP-SAT, so this test does not need Gurobi.
    body = TestClient(app).post("/v1/exam-timetables/generate",
                                json={"input": SMALL_INPUT, "options": {"explain": False, "solver": "cp-sat"}}).json()

    assert body["explanation"] is None
    assert body["output"]["status"] in ("OPTIMAL", "FEASIBLE")  # the CP-SAT solver is connected