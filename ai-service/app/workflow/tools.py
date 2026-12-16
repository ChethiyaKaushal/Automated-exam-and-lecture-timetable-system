"""LangChain tools used by the scheduling workflow.

The tools do the exact work; the AI only decides which tool to use and explains the result.
The LangGraph workflow (graph.py) calls them today; Gemini will call the same tools in ATG-104.
"""

from collections import defaultdict
from dataclasses import dataclass

from langchain_core.tools import BaseTool, tool

from app import solver_gateway
from app.schemas import SolverInput, SolverOutput
from app.schemas.solver_input import ConflictType
from app.schemas.solver_output import DiagnosticCode

# What the admin can do about each solver diagnostic.
ADVICE = {
    DiagnosticCode.NO_VENUE_OF_TYPE: "Add a venue of the required type or change the exam's venue type.",
    DiagnosticCode.CAPACITY_TOO_SMALL: "Add a larger venue or allow the exam to use more halls.",
    DiagnosticCode.EXAM_LONGER_THAN_SESSION: "Shorten the exam or use longer exam sessions.",
    DiagnosticCode.NO_VALID_START: "Check the exam's duration, venues and unavailable timeslots.",
    DiagnosticCode.FIXED_ASSIGNMENT_INVALID: "Check the fixed venues for this exam.",
    DiagnosticCode.FIXED_ASSIGNMENT_CONFLICT: "Two exams with fixed venues cannot both fit. Change one of them.",
    DiagnosticCode.NOT_ENOUGH_DAYS: "Add exam days to the period.",
    DiagnosticCode.CONFLICTING_RULES: "Relax one of the clashing rules, for example add days or venues.",
    DiagnosticCode.TIME_LIMIT_REACHED: "Try again with a longer time limit.",
    DiagnosticCode.INTERNAL_ERROR: "Generate with the Java engine and report the error.",
    DiagnosticCode.NO_SOLUTION_FOUND: "Add exam days or venues and try again.",
    DiagnosticCode.PARTIAL_SCHEDULE: "Add exam days or venues, or place the remaining exams manually.",
}


def check_timetable(problem: SolverInput, output: SolverOutput) -> list[str]:
    """Re-check a solver result against the hard rules. Returns the problems found (empty = valid)."""
    exams = {exam.requirement_id: exam for exam in problem.exams}
    venues = {venue.venue_id: venue for venue in problem.venues}
    slots = {slot.timeslot_id: slot for slot in problem.timeslots}
    fixed = {item.requirement_id: set(item.venue_ids) for item in problem.fixed_assignments}
    issues: list[str] = []

    windows: dict[int, list[tuple]] = defaultdict(list)
    last_start: dict[int, tuple[int, int]] = {}
    seats_used: dict[tuple[int, int], int] = defaultdict(int)
    group_seats: dict[tuple[int, int], int] = defaultdict(int)

    for assignment in output.assignments:
        rid = assignment.requirement_id
        exam = exams.get(rid)
        if exam is None:
            issues.append(f"Requirement {rid} is not an exam in this period.")
            continue
        name = exam.module_code
        windows[rid].append((assignment.date, assignment.start_time, assignment.end_time))
        last_start[rid] = max(last_start.get(rid, (0, 0)), (assignment.part, assignment.start_timeslot_id))

        used_slots = [slots.get(slot_id) for slot_id in assignment.timeslot_ids]
        if None in used_slots:
            issues.append(f"{name} uses a timeslot that is not in this period.")
            continue
        if any(slot.date != assignment.date for slot in used_slots) \
                or any(a.end_time != b.start_time for a, b in zip(used_slots, used_slots[1:])) \
                or used_slots[0].start_time != assignment.start_time:
            issues.append(f"{name} does not use back-to-back timeslots on one day.")

        for allocation in assignment.venues:
            venue = venues.get(allocation.venue_id)
            if venue is None:
                issues.append(f"{name} uses unknown venue {allocation.venue_id}.")
                continue
            if exam.required_venue_type is not None and venue.venue_type != exam.required_venue_type:
                issues.append(f"{name} needs a {exam.required_venue_type.value} but uses {venue.venue_name}.")
            if rid in fixed and venue.venue_id not in fixed[rid]:
                issues.append(f"{name} must use its fixed venues but uses {venue.venue_name}.")
            if set(assignment.timeslot_ids) & set(venue.unavailable_timeslot_ids):
                issues.append(f"{venue.venue_name} is unavailable during {name}.")
            for slot_id in assignment.timeslot_ids:
                seats_used[(venue.venue_id, slot_id)] += allocation.allocated_count
            for group in allocation.groups:
                group_seats[(rid, group.group_id)] += group.allocated_count

    for (venue_id, slot_id), used in seats_used.items():
        venue = venues.get(venue_id)
        if used > venue.exam_capacity:
            slot = slots[slot_id]
            issues.append(f"{venue.venue_name} has {used} students but {venue.exam_capacity} seats "
                          f"on {slot.date} at {slot.start_time:%H:%M}.")

    unscheduled = {item.requirement_id for item in output.unscheduled}
    for rid, exam in exams.items():
        if rid not in windows:
            if rid not in unscheduled:
                issues.append(f"{exam.module_code} is neither scheduled nor reported as unscheduled.")
            continue
        for group in exam.groups:
            seated = group_seats.get((rid, group.group_id), 0)
            if seated != group.student_count:
                issues.append(f"{exam.module_code} group {group.group_id} has {seated} of "
                              f"{group.student_count} students seated.")

    for pair in problem.conflict_pairs:
        first, second = windows.get(pair.first_requirement_id), windows.get(pair.second_requirement_id)
        if not first or not second:
            continue
        names = f"{exams[pair.first_requirement_id].module_code} and {exams[pair.second_requirement_id].module_code}"
        if pair.conflict_type == ConflictType.DIFFERENT_DAY:
            if {w[0] for w in first} & {w[0] for w in second}:
                issues.append(f"{names} share students and must be on different days.")
        elif any(a[0] == b[0] and a[1] < b[2] and b[1] < a[2] for a in first for b in second):
            issues.append(f"{names} share students and overlap.")

    for group in problem.shared_exam_groups:
        # With a split exam, the others start with its evening part (its last part).
        starts = {last_start[rid][1] for rid in group.requirement_ids if rid in last_start}
        if len(starts) > 1:
            codes = ", ".join(exams[rid].module_code for rid in group.requirement_ids)
            issues.append(f"Shared paper {codes} does not start at the same time.")
    return issues


def summarize_diagnostics(problem: SolverInput, output: SolverOutput) -> list[str]:
    """Turn the solver's diagnostics and unscheduled exams into admin-readable hints."""
    codes = {exam.requirement_id: exam.module_code for exam in problem.exams}
    hints: list[str] = []
    for diagnostic in output.diagnostics:
        modules = ", ".join(codes.get(rid, str(rid)) for rid in diagnostic.requirement_ids)
        line = diagnostic.message + (f" (Exams: {modules}.)" if modules else "")
        advice = ADVICE.get(diagnostic.code)
        hints.append(f"{line} {advice}" if advice else line)
    for exam in output.unscheduled:
        hints.append(exam.message)
    return hints


@dataclass
class ToolContext:
    """The request the tools work on, and the latest result they produced or checked."""

    problem: SolverInput
    solve_fn: solver_gateway.SolveFunction
    output: SolverOutput | None = None


def build_tools(ctx: ToolContext) -> dict[str, BaseTool]:
    """LangChain tools bound to one request, so a caller (the graph or Gemini) passes only small arguments."""

    @tool
    def solve_timetable(time_limit_seconds: float) -> SolverOutput:
        """Run the CP-SAT solver for this exam period and return its result."""
        ctx.output = solver_gateway.run(ctx.solve_fn, ctx.problem, time_limit_seconds)
        return ctx.output

    @tool
    def check_latest_timetable() -> list[str]:
        """Re-check the latest solver result for clashes, full halls and broken venue rules."""
        return check_timetable(ctx.problem, ctx.output) if ctx.output else ["No timetable yet."]

    @tool
    def explain_solver_problems() -> list[str]:
        """List why the latest solver result is missing exams or has no timetable, with what to change."""
        return summarize_diagnostics(ctx.problem, ctx.output) if ctx.output else []

    return {t.name: t for t in (solve_timetable, check_latest_timetable, explain_solver_problems)}