import copy
import json
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from app.config import load_settings
from app.main import app, get_explainer, get_solver
from app.schemas import SolverInput, SolverOutput
from app.workflow import run_workflow
from app.workflow import explainer as explainer_module
from app.workflow.explainer import SYSTEM_PROMPT, ExplainFacts, gemini_explainer

FIXTURES = Path(__file__).parent / "fixtures"
SMALL_INPUT = json.loads((FIXTURES / "small_input.json").read_text(encoding="utf-8"))
SMALL_OUTPUT = json.loads((FIXTURES / "small_output.json").read_text(encoding="utf-8"))
PROBLEM = SolverInput.model_validate(SMALL_INPUT)


def fixed(result: SolverOutput):
    return lambda problem, time_limit: result


def infeasible() -> SolverOutput:
    return SolverOutput.model_validate({
        "status": "INFEASIBLE", "periodId": 1,
        "diagnostics": [{"code": "NOT_ENOUGH_DAYS", "source": "PRECHECK",
                         "message": "The exams need at least 12 days but the period has 10.",
                         "requirementIds": [105]}],
        "stats": {"solveTimeSeconds": 0.0, "timeLimitSeconds": 60.0},
    })


class RecordingExplainer:
    def __init__(self, reply="Gemini says hello."):
        self.reply = reply
        self.facts: list[ExplainFacts] = []

    def __call__(self, facts: ExplainFacts) -> str:
        self.facts.append(facts)
        return self.reply


# ---------- workflow ----------

def test_gemini_writes_the_explanation_from_the_tool_facts():
    gemini = RecordingExplainer("Two days are missing. Add two exam days and generate again.")

    result = run_workflow(PROBLEM, fixed(infeasible()), 60, gemini)

    assert result.explanation == "Two days are missing. Add two exam days and generate again."
    assert result.steps[-1] == "explain: written by Gemini."
    facts = gemini.facts[0]
    assert facts.status == "INFEASIBLE"
    assert facts.total_exams == 5 and facts.placed_exams == 0
    assert any("need at least 12 days" in problem and "Add exam days" in problem for problem in facts.problems)
    assert facts.fallback.startswith("No timetable can satisfy every rule")


def test_gemini_does_not_change_the_timetable():
    solved = SolverOutput.model_validate(copy.deepcopy(SMALL_OUTPUT))

    result = run_workflow(PROBLEM, fixed(solved), 60, RecordingExplainer("All good."))

    assert result.output == solved
    assert result.explanation == "All good."


def test_safety_check_issues_reach_gemini():
    data = copy.deepcopy(SMALL_OUTPUT)
    exam = next(a for a in data["assignments"] if a["requirementId"] == 103)
    exam.update(startTimeslotId=8, startTime="14:00", endTime="17:00", timeslotIds=[8, 9, 10, 11, 12, 13])
    gemini = RecordingExplainer()

    run_workflow(PROBLEM, fixed(SolverOutput.model_validate(data)), 60, gemini)

    assert any("does not start at the same time" in issue for issue in gemini.facts[0].issues)
    assert gemini.facts[0].status == "MODEL_INVALID"


def test_gemini_failure_keeps_the_fixed_text():
    def broken(facts):
        raise TimeoutError("Gemini did not answer")

    result = run_workflow(PROBLEM, fixed(infeasible()), 60, broken)

    assert result.explanation.startswith("No timetable can satisfy every rule")
    assert result.steps[-1] == "explain: fixed text (Gemini failed: TimeoutError)."


def test_empty_gemini_reply_keeps_the_fixed_text():
    result = run_workflow(PROBLEM, fixed(infeasible()), 60, RecordingExplainer(""))

    assert result.explanation.startswith("No timetable can satisfy every rule")
    assert result.steps[-1] == "explain: fixed text (Gemini returned nothing)."


def test_without_gemini_the_fixed_text_is_used():
    result = run_workflow(PROBLEM, fixed(infeasible()), 60)

    assert result.explanation.startswith("No timetable can satisfy every rule")
    assert result.steps[-1] == "explain: fixed text (Gemini not configured)."


# ---------- Gemini client ----------

def test_no_api_key_means_no_explainer():
    assert gemini_explainer(load_settings()) is None


def test_gemini_client_sends_the_rules_and_the_facts(monkeypatch):
    sent = {}

    class FakeGemini:
        def __init__(self, **kwargs):
            sent["kwargs"] = kwargs

        def invoke(self, messages):
            sent["messages"] = messages
            return AIMessage(content=[{"type": "text", "text": "  Add two exam days.  "}])

    import langchain_google_genai
    monkeypatch.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", FakeGemini)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    explainer_module._cached_explainer.cache_clear()
    try:
        explain = gemini_explainer(load_settings())
        facts = ExplainFacts("INFEASIBLE", 5, 0, 0, 5, 2, 3, ["Not enough days. Add exam days to the period."], [],
                             "No timetable can satisfy every rule for this exam period.")

        assert explain(facts) == "Add two exam days."
    finally:
        explainer_module._cached_explainer.cache_clear()

    assert sent["kwargs"]["model"] == "gemini-test"
    assert sent["kwargs"]["google_api_key"] == "test-key"
    system, human = sent["messages"]
    assert system.content == SYSTEM_PROMPT
    assert "Never propose times or venues" in system.content
    assert "Solver status: INFEASIBLE" in human.content
    assert "- Not enough days. Add exam days to the period." in human.content

def test_cut_off_gemini_reply_is_never_shown(monkeypatch):
    class CutOffGemini:
        def __init__(self, **kwargs):
            pass

        def invoke(self, messages):
            return AIMessage(content="A complete timetable was successfully found, scheduling all 1",
                             response_metadata={"finish_reason": "MAX_TOKENS"})

    import langchain_google_genai
    monkeypatch.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", CutOffGemini)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    explainer_module._cached_explainer.cache_clear()
    try:
        result = run_workflow(PROBLEM, fixed(SolverOutput.model_validate(copy.deepcopy(SMALL_OUTPUT))), 60,
                              gemini_explainer(load_settings()))
    finally:
        explainer_module._cached_explainer.cache_clear()

    assert result.explanation == "All 5 exams were scheduled over 2 days without clashes."
    assert result.steps[-1] == "explain: fixed text (Gemini failed: IncompleteReplyError)."


# ---------- API ----------

def test_generate_uses_gemini_for_the_explanation():
    app.dependency_overrides[get_solver] = lambda: fixed(infeasible())
    app.dependency_overrides[get_explainer] = lambda: RecordingExplainer("Add two exam days.")
    try:
        body = TestClient(app).post("/v1/exam-timetables/generate", json={"input": SMALL_INPUT}).json()
    finally:
        app.dependency_overrides.clear()

    assert body["explanation"] == "Add two exam days."
    assert body["steps"][-1] == "explain: written by Gemini."


def test_gemini_is_not_asked_when_no_explanation_is_wanted():
    gemini = RecordingExplainer()
    app.dependency_overrides[get_solver] = lambda: fixed(infeasible())
    app.dependency_overrides[get_explainer] = lambda: gemini
    try:
        body = TestClient(app).post("/v1/exam-timetables/generate",
                                    json={"input": SMALL_INPUT, "options": {"explain": False}}).json()
    finally:
        app.dependency_overrides.clear()

    assert body["explanation"] is None
    assert gemini.facts == []