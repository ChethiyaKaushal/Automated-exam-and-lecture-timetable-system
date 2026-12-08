"""LangGraph scheduling workflow.

    check_input -> solve -+-> verify ---+-> explain -> END
                          |             |
                          +-> diagnose -+
    (solve goes to diagnose when there is no timetable;
     verify goes to diagnose when the result is partial or fails the safety check)

Every step calls a LangChain tool from tools.py. explain asks Gemini (explainer.py) to write the admin
explanation from the tools' facts, and keeps the fixed text when Gemini is not configured or fails.
"""

import operator
from dataclasses import dataclass
from typing import Annotated, TypedDict

from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from app import solver_gateway
from app.schemas import SolverInput, SolverOutput
from app.schemas.solver_output import SOLVED, SolveStatus
from app.workflow.explainer import Explainer, ExplainFacts
from app.workflow.tools import ToolContext, build_tools

NOT_SOLVED_TEXT = {
    SolveStatus.INFEASIBLE: "No timetable can satisfy every rule for this exam period.",
    SolveStatus.UNKNOWN: "The solver reached its time limit before finding a timetable.",
    SolveStatus.MODEL_INVALID: "The timetable could not be generated.",
}


class WorkflowState(TypedDict, total=False):
    problem: SolverInput
    time_limit_seconds: float
    context: ToolContext
    tools: dict[str, BaseTool]
    explainer: Explainer | None
    output: SolverOutput
    issues: list[str]
    hints: list[str]
    explanation: str
    steps: Annotated[list[str], operator.add]


@dataclass(frozen=True)
class WorkflowResult:
    output: SolverOutput
    explanation: str
    steps: list[str]


def check_input(state: WorkflowState) -> dict:
    # The request was already validated against SolverInput; the solver's own prechecks find the rest.
    problem = state["problem"]
    days = len({slot.date for slot in problem.timeslots})
    return {"steps": [f"check_input: {len(problem.exams)} exams, {len(problem.venues)} venues, "
                      f"{days} days, {len(problem.conflict_pairs)} clashing pairs."]}


def solve(state: WorkflowState) -> dict:
    output = state["tools"]["solve_timetable"].invoke({"time_limit_seconds": state["time_limit_seconds"]})
    return {"output": output,
            "steps": [f"solve: {output.status.value} in {output.stats.solve_time_seconds:.1f} s."]}


def verify(state: WorkflowState) -> dict:
    issues = state["tools"]["check_latest_timetable"].invoke({})
    if not issues:
        return {"issues": [], "steps": ["verify: no clashes, full halls or venue rule problems."]}
    # Never pass on a timetable that breaks a hard rule.
    problem, output = state["problem"], state["output"]
    rejected = solver_gateway.failure(
        problem, output.stats.time_limit_seconds, output.stats.solve_time_seconds,
        "The solver result failed the safety check: " + " ".join(issues[:3]))
    state["context"].output = rejected  # later tools see the rejected result, not the unsafe one
    return {"issues": issues, "output": rejected,
            "steps": [f"verify: {len(issues)} problems, result rejected."]}


def diagnose(state: WorkflowState) -> dict:
    hints = state["tools"]["explain_solver_problems"].invoke({})
    return {"hints": hints, "steps": [f"diagnose: {len(hints)} problems explained."]}


def explain(state: WorkflowState) -> dict:
    problem, output = state["problem"], state["output"]
    total = len(problem.exams)
    if output.status in SOLVED:
        placed = len({assignment.requirement_id for assignment in output.assignments})
        days = len({assignment.date for assignment in output.assignments})
        if placed == total:
            text = f"All {total} exams were scheduled over {days} days without clashes."
        else:
            text = f"{placed} of {total} exams were scheduled. {total - placed} could not be placed."
    else:
        text = NOT_SOLVED_TEXT.get(output.status, "The timetable could not be generated.")
    hints = state.get("hints") or []
    if hints:
        text += " " + " ".join(hints[:5])

    explainer = state.get("explainer")
    if explainer is None:
        return {"explanation": text, "steps": ["explain: fixed text (Gemini not configured)."]}
    facts = ExplainFacts(
        status=output.status.value,
        total_exams=total,
        placed_exams=len({assignment.requirement_id for assignment in output.assignments}),
        days_used=len({assignment.date for assignment in output.assignments}),
        venues=len(problem.venues),
        exam_days=len({slot.date for slot in problem.timeslots}),
        clashing_pairs=len(problem.conflict_pairs),
        problems=hints,
        issues=state.get("issues") or [],
        fallback=text,
    )
    try:
        written = explainer(facts)
    except Exception as error:  # Gemini is optional: a network or quota error must not lose the timetable
        return {"explanation": text, "steps": [f"explain: fixed text (Gemini failed: {type(error).__name__})."]}
    if not written:
        return {"explanation": text, "steps": ["explain: fixed text (Gemini returned nothing)."]}
    return {"explanation": written, "steps": ["explain: written by Gemini."]}


def _after_solve(state: WorkflowState) -> str:
    return "verify" if state["output"].status in SOLVED else "diagnose"


def _after_verify(state: WorkflowState) -> str:
    output = state["output"]
    return "diagnose" if state["issues"] or output.unscheduled or output.diagnostics else "explain"


def build_graph():
    graph = StateGraph(WorkflowState)
    graph.add_node("check_input", check_input)
    graph.add_node("solve", solve)
    graph.add_node("verify", verify)
    graph.add_node("diagnose", diagnose)
    graph.add_node("explain", explain)
    graph.add_edge(START, "check_input")
    graph.add_edge("check_input", "solve")
    graph.add_conditional_edges("solve", _after_solve, ["verify", "diagnose"])
    graph.add_conditional_edges("verify", _after_verify, ["diagnose", "explain"])
    graph.add_edge("diagnose", "explain")
    graph.add_edge("explain", END)
    return graph.compile()


WORKFLOW = build_graph()


def run_workflow(problem: SolverInput, solve_fn: solver_gateway.SolveFunction,
                 time_limit_seconds: float, explainer: Explainer | None = None) -> WorkflowResult:
    context = ToolContext(problem=problem, solve_fn=solve_fn)
    final = WORKFLOW.invoke({
        "problem": problem,
        "time_limit_seconds": time_limit_seconds,
        "context": context,
        "tools": build_tools(context),
        "explainer": explainer,
        "steps": [],
    })
    return WorkflowResult(output=final["output"], explanation=final["explanation"], steps=final["steps"])