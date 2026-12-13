"""Exam rules of the CP-SAT solver.

Hard: H1-H4, H6-H9.
Soft, in strict priority order S-a > S-d > S-b > S-e > S-c:
  S-a  proper + proper pair not on adjacent calendar days
  S-d  repeat-student (NO_TIME_OVERLAP) pair not on the same day
  S-b  balance the number of students per session
  S-e  balance the number of students per exam day
  S-c  big exams in the morning session
"""

from dataclasses import dataclass

from ortools.sat.python import cp_model

from app.schemas.solver_input import (
    SLOT_MINUTES,
    ConflictPair,
    ConflictType,
    Exam,
    SharedExamGroup,
    SolverInput,
    VenueType,
)
from app.schemas.solver_output import Diagnostic, DiagnosticCode, DiagnosticSource
from app.solver.model import SolverContext

# S-c: exams with at least this many students prefer the morning session.
BIG_EXAM_STUDENTS = 500


@dataclass
class PartVars:
    """Stores decision variables and scheduling details for one exam part."""

    part: int
    student_count: int
    starts: dict[int, cp_model.IntVar]
    start_index: cp_model.IntVar
    session: cp_model.IntVar
    covered_slots: dict[int, list[int]]


@dataclass
class ExamVars:
    """Variables of one exam."""

    day: cp_model.IntVar
    parts: dict[int, PartVars]
    is_split: bool


# ---------- Helpers ----------


def slot_index(ctx: SolverContext) -> dict[int, int]:
    """Returns the index of each timeslot in session order."""
    slots = [slot for session in ctx.sessions for slot in session]
    return {slot.timeslot_id: index for index, slot in enumerate(slots)}


def valid_starts(exam: Exam, ctx: SolverContext) -> list[int]:
    """Returns the first slot of each session that can fit the exam."""
    return [session[0].timeslot_id for session in ctx.sessions if exam.slot_count <= len(session)]


def _fixed_capacity(exam: Exam, data: SolverInput) -> int | None:
    """Returns the total capacity of the exam's fixed venues."""
    fixed = next(
        (f for f in data.fixed_assignments if f.requirement_id == exam.requirement_id),
        None
    )
    if fixed is None:
        return None
    capacity = {venue.venue_id: venue.exam_capacity for venue in data.venues}
    return sum(capacity[venue_id] for venue_id in fixed.venue_ids)


def is_split_exam(exam: Exam, data: SolverInput) -> bool:
    """Checks whether a drawing exam needs to be split due to limited venue capacity."""
    if exam.required_venue_type != VenueType.DRAWING_OFFICE:
        return False
    capacity = _fixed_capacity(exam, data)
    return capacity is not None and capacity < exam.student_count


def _split_days(exam: Exam, ctx: SolverContext) -> list[tuple[int, int]]:
    """Returns valid morning and evening start slots for split exams."""
    sessions_by_date: dict = {}
    for session in ctx.sessions:
        sessions_by_date.setdefault(session[0].date, []).append(session)
    return [
        (sessions[0][0].timeslot_id, sessions[1][0].timeslot_id)
        for sessions in sessions_by_date.values()
        if len(sessions) >= 2 and all(exam.slot_count <= len(session) for session in sessions[:2])
    ]


# ---------- Precheck ----------


def _diagnostic(
        code: DiagnosticCode,
        exam: Exam,
        message: str,
        details: dict | None = None,
        requirement_ids: list[int] | None = None
) -> Diagnostic:
    return Diagnostic(
        code=code,
        source=DiagnosticSource.PRECHECK,
        message=message,
        requirement_ids=requirement_ids or [exam.requirement_id],
        details=details or {},
    )


def precheck_exams(ctx: SolverContext) -> list[Diagnostic]:
    """Checks exams before scheduling and returns one diagnostic per invalid exam."""
    data = ctx.data
    group_of = {rid: group.requirement_ids for group in data.shared_exam_groups for rid in group.requirement_ids}
    longest = max(len(session) for session in ctx.sessions) * SLOT_MINUTES
    diagnostics = []
    for exam in data.exams:
        code = exam.module_code
        if not valid_starts(exam, ctx):
            diagnostics.append(_diagnostic(
                DiagnosticCode.EXAM_LONGER_THAN_SESSION, exam,
                f"{code} needs {exam.duration_minutes} minutes but the longest session is {longest} minutes.",
                {"examMinutes": exam.duration_minutes, "longestSessionMinutes": longest},
            ))
            continue
        if not is_split_exam(exam, data):
            continue
        # A shared paper is scheduled as a whole or not at all, so a failure names the whole group.
        group = list(group_of.get(exam.requirement_id, [exam.requirement_id]))
        if any(exam.requirement_id in diagnostic.requirement_ids for diagnostic in diagnostics):
            continue  # already reported with its group
        others = [other for other in data.exams if other.requirement_id in group and other is not exam]
        capacity = _fixed_capacity(exam, data)
        # The other exams of the paper sit with the evening part, in the same drawing offices.
        evening = exam.student_count - capacity
        joining = sum(other.student_count for other in others
                      if other.required_venue_type == VenueType.DRAWING_OFFICE)
        if exam.student_count > 2 * capacity:
            diagnostics.append(_diagnostic(
                DiagnosticCode.FIXED_ASSIGNMENT_INVALID, exam,
                f"{code} has {exam.student_count} students but its drawing offices seat only {capacity}, "
                f"so even a morning and an evening part ({2 * capacity} seats) are not enough.",
                {"students": exam.student_count, "capacity": capacity}, group,
            ))
        elif any(is_split_exam(other, data) for other in others):
            diagnostics.append(_diagnostic(
                DiagnosticCode.CONFLICTING_RULES, exam,
                f"{code} shares its paper with another exam that must also be split into a morning and an "
                f"evening part. Only one exam of a shared paper can be split.", None, group,
            ))
        elif evening + joining > capacity:
            names = ", ".join(other.module_code for other in others)
            diagnostics.append(_diagnostic(
                DiagnosticCode.FIXED_ASSIGNMENT_INVALID, exam,
                f"{code} shares its paper with {names}, so they sit with its evening part. That needs "
                f"{evening + joining} seats ({evening} + {joining}) but the drawing offices seat only {capacity}.",
                {"students": evening + joining, "capacity": capacity}, group,
            ))
        elif not _split_days(exam, ctx):
            diagnostics.append(_diagnostic(
                DiagnosticCode.NO_VALID_START, exam,
                f"{code} must be split into a morning and an evening part, "
                f"but no date has two sessions long enough.", None, group,
            ))
    return diagnostics


# ---------- Variables ----------


def _new_part(
        ctx: SolverContext,
        exam: Exam,
        part: int,
        student_count: int,
        starts: list[int]
) -> PartVars:
    model = ctx.model
    index = slot_index(ctx)
    name = f"exam{exam.requirement_id}_part{part}"
    covered = {}
    for start in starts:
        session = ctx.sessions[ctx.session_of[start]]
        covered[start] = [slot.timeslot_id for slot in session[: exam.slot_count]]
    return PartVars(
        part=part,
        student_count=student_count,
        starts={start: model.new_bool_var(f"{name}_start{start}") for start in starts},
        start_index=model.new_int_var_from_domain(
            cp_model.Domain.from_values(sorted(index[start] for start in starts)), f"{name}_index"
        ),
        session=model.new_int_var_from_domain(
            cp_model.Domain.from_values(sorted({ctx.session_of[start] for start in starts})), f"{name}_session"
        ),
        covered_slots=covered,
    )


def add_exam_variables(ctx: SolverContext) -> None:
    """Creates ExamVars for every exam not named in ctx.diagnostics (run precheck_exams first)."""
    data = ctx.data
    skipped = {rid for diagnostic in ctx.diagnostics for rid in diagnostic.requirement_ids}
    for exam in data.exams:
        rid = exam.requirement_id
        if rid in skipped:
            continue
        if is_split_exam(exam, data):
            capacity = _fixed_capacity(exam, data)
            mornings, evenings = zip(*_split_days(exam, ctx))
            parts = {
                1: _new_part(ctx, exam, 1, capacity, list(mornings)),
                2: _new_part(ctx, exam, 2, exam.student_count - capacity, list(evenings)),
            }
        else:
            parts = {1: _new_part(ctx, exam, 1, exam.student_count, valid_starts(exam, ctx))}
        days = sorted({ctx.day_index[start] for start in parts[1].starts})
        day = ctx.model.new_int_var_from_domain(cp_model.Domain.from_values(days), f"exam{rid}_day")
        ctx.exam_vars[rid] = ExamVars(day=day, parts=parts, is_split=len(parts) == 2)


# ---------- Constraints ----------


def _add_start(
        ctx: SolverContext,
        exam: ExamVars,
        part: PartVars,
        index: dict[int, int]
) -> None:
    """H1: Ensures that each exam part has exactly one starting slot and links it to the correct day, session and index."""
    model = ctx.model
    model.add_exactly_one(part.starts.values())
    for start, chosen in part.starts.items():
        model.add(part.start_index == index[start]).only_enforce_if(chosen)
        model.add(part.session == ctx.session_of[start]).only_enforce_if(chosen)
        model.add(exam.day == ctx.day_index[start]).only_enforce_if(chosen)


def _add_split_link(
        ctx: SolverContext,
        exam: ExamVars
) -> None:
    """H4: Ensures that both parts of a split exam are scheduled on the same day."""
    # Both start dicts were built from the same list of days, in the same order.
    for morning, evening in zip(exam.parts[1].starts.values(), exam.parts[2].starts.values()):
        ctx.model.add(morning == evening)


def _add_no_time_overlap(
        ctx: SolverContext,
        a: ExamVars,
        b: ExamVars
) -> None:
    """H6: Prevents conflicting exams from being scheduled in the same session."""
    if a.is_split or b.is_split:
        ctx.model.add(a.day != b.day)
        return
    for part_a in a.parts.values():
        for part_b in b.parts.values():
            ctx.model.add(part_a.session != part_b.session)


def _add_different_day(ctx: SolverContext, a: ExamVars, b: ExamVars) -> None:
    """H7: Ensures that two exams are scheduled on different days."""
    ctx.model.add(a.day != b.day)


def _add_gap(ctx: SolverContext, earlier: int, later: int, gap: int) -> None:
    """H8: Ensures the required number of calendar days between two exams."""
    if gap <= 0:
        return
    model = ctx.model
    day_e, day_x = ctx.exam_vars[earlier].day, ctx.exam_vars[later].day
    before = model.new_bool_var(f"gap_{earlier}_before_{later}")
    model.add(day_e <= day_x - gap - 1).only_enforce_if(before)
    model.add(day_e >= day_x).only_enforce_if(~before)


def _add_gap_days(ctx: SolverContext, pair: ConflictPair, exams: dict[int, Exam]) -> None:
    """Applies exam gap rules in both directions based on proper student availability."""
    first, second = pair.first_requirement_id, pair.second_requirement_id
    if pair.first_has_proper_students:
        _add_gap(ctx, earlier=first, later=second, gap=exams[second].exam_gap_days)
    if pair.second_has_proper_students:
        _add_gap(ctx, earlier=second, later=first, gap=exams[first].exam_gap_days)


def _add_shared_start(ctx: SolverContext, group: SharedExamGroup) -> None:
    """H9: all exams of a shared group start in the same slot; with a split exam, its evening part."""
    members = [ctx.exam_vars[rid] for rid in group.requirement_ids if rid in ctx.exam_vars]
    # The last part: 2 for the split exam, 1 for every other exam.
    last_parts = [member.parts[max(member.parts)] for member in members]
    for part in last_parts[1:]:
        ctx.model.add(part.start_index == last_parts[0].start_index)

def _add_adjacent_day_penalty(ctx: SolverContext, first: int, second: int, weight: int) -> None:
    """S-a: penalise a proper + proper pair on adjacent calendar days (a free day between is preferred)."""
    model = ctx.model
    last_day = max(ctx.day_index.values())
    name = f"adjacent_{first}_{second}"
    diff = model.new_int_var(-last_day, last_day, f"{name}_diff")
    model.add(diff == ctx.exam_vars[first].day - ctx.exam_vars[second].day)
    # The penalty is forced to 1 on an adjacent day; minimizing keeps it 0 otherwise.
    for step, label in ((1, "plus"), (-1, "minus")):
        penalty = model.new_bool_var(f"{name}_{label}")
        model.add(diff != step).only_enforce_if(~penalty)
        ctx.objective_terms.append(weight * penalty)


def _add_same_day_repeat_penalty(ctx: SolverContext, a: ExamVars, b: ExamVars, weight: int) -> None:
    """S-d: penalise a NO_TIME_OVERLAP pair on the same day (repeat students prefer different days)."""
    # A split exam already gets a different day from H6.
    if a.is_split or b.is_split:
        return
    penalty = ctx.model.new_bool_var(f"same_day_{a.day.name}_{b.day.name}")
    ctx.model.add(a.day != b.day).only_enforce_if(~penalty)
    ctx.objective_terms.append(weight * penalty)


def _add_session_load_balance(ctx: SolverContext, total_students: int, weight: int) -> None:
    """S-b: balance the number of students per session (minimize the busiest session)."""
    model = ctx.model
    loads: list[list] = [[] for _ in ctx.sessions]
    for exam in ctx.exam_vars.values():
        for part in exam.parts.values():
            for start, chosen in part.starts.items():
                loads[ctx.session_of[start]].append(part.student_count * chosen)
    max_load = model.new_int_var(0, total_students, "max_session_load")
    for terms in loads:
        if terms:
            model.add(max_load >= sum(terms))
    ctx.objective_terms.append(weight * max_load)


def _add_day_load_balance(ctx: SolverContext, total_students: int, weight: int) -> None:
    """S-e: balance the number of students per exam day (busiest day minus quietest day)."""
    # Only dates with timeslots count; weekends without slots are not exam days.
    days = sorted(set(ctx.day_index.values()))
    if len(days) < 2:
        return
    model = ctx.model
    loads: dict[int, list] = {day: [] for day in days}
    for exam in ctx.exam_vars.values():
        for part in exam.parts.values():
            for start, chosen in part.starts.items():
                loads[ctx.day_index[start]].append(part.student_count * chosen)
    max_day = model.new_int_var(0, total_students, "max_day_load")
    min_day = model.new_int_var(0, total_students, "min_day_load")
    for terms in loads.values():
        load = sum(terms)
        model.add(max_day >= load)
        model.add(min_day <= load)
    ctx.objective_terms.append(weight * (max_day - min_day))


def _add_big_exam_morning_penalty(ctx: SolverContext, weight: int) -> None:
    """S-c: big exams (>= BIG_EXAM_STUDENTS) prefer the morning session."""
    first_session_of_date: dict = {}
    for number, session in enumerate(ctx.sessions):
        first_session_of_date.setdefault(session[0].date, number)
    for exam in _big_exams(ctx):
        for start, chosen in exam.parts[1].starts.items():
            # Evening = any session of the date after its first one.
            if ctx.session_of[start] != first_session_of_date[ctx.slot_by_id[start].date]:
                ctx.objective_terms.append(weight * chosen)


# ---------- Soft weights ----------


@dataclass
class SoftWeights:
    """Integer weights for the strict order S-a > S-d > S-b > S-e > S-c."""

    a: int
    d: int
    b: int
    e: int
    c: int


def _total_students(ctx: SolverContext) -> int:
    return sum(exam.student_count for exam in ctx.data.exams if exam.requirement_id in ctx.exam_vars)


def _big_exams(ctx: SolverContext) -> list[ExamVars]:
    """S-c candidates: exams with variables, not split, with at least BIG_EXAM_STUDENTS students."""
    return [
        ctx.exam_vars[exam.requirement_id]
        for exam in ctx.data.exams
        if exam.requirement_id in ctx.exam_vars
        and not ctx.exam_vars[exam.requirement_id].is_split
        and exam.student_count >= BIG_EXAM_STUDENTS
    ]


def _is_repeat_pair(ctx: SolverContext, pair: ConflictPair) -> bool:
    """S-d candidate: a NO_TIME_OVERLAP pair whose exams both have variables and are not split."""
    a = ctx.exam_vars.get(pair.first_requirement_id)
    b = ctx.exam_vars.get(pair.second_requirement_id)
    return (
        pair.conflict_type == ConflictType.NO_TIME_OVERLAP
        and a is not None and b is not None
        and not a.is_split and not b.is_split
    )


def _soft_weights(ctx: SolverContext) -> SoftWeights:
    """Weights that make the soft rules lexicographic: S-a > S-d > S-b > S-e > S-c."""
    total = _total_students(ctx)
    big = len(_big_exams(ctx))
    repeat_pairs = sum(1 for pair in ctx.data.conflict_pairs if _is_repeat_pair(ctx, pair))
    # Each weight is larger than the largest possible total of all lower levels
    # (S-c <= big, S-e <= total, S-b <= total, S-d <= repeat_pairs),
    # so a higher priority is never made worse to improve a lower one.
    c = 1
    e = big + 1
    b = e * (total + 1)
    d = b * (total + 1)
    a = d * (repeat_pairs + 1)
    return SoftWeights(a=a, d=d, b=b, e=e, c=c)


def add_exam_constraints(ctx: SolverContext) -> None:
    """Adds H1, H4, H6, H7, H8, H9 and the S-a / S-d / S-b / S-e / S-c objective terms for ctx.exam_vars."""
    index = slot_index(ctx)
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    weights = _soft_weights(ctx)

    for exam in ctx.exam_vars.values():
        for part in exam.parts.values():
            _add_start(ctx, exam, part, index)
        if exam.is_split:
            _add_split_link(ctx, exam)

    for pair in ctx.data.conflict_pairs:
        a = ctx.exam_vars.get(pair.first_requirement_id)
        b = ctx.exam_vars.get(pair.second_requirement_id)
        if a is None or b is None:
            continue
        if pair.conflict_type == ConflictType.NO_TIME_OVERLAP:
            _add_no_time_overlap(ctx, a, b)
            _add_same_day_repeat_penalty(ctx, a, b, weights.d)
        else:
            _add_different_day(ctx, a, b)
            _add_adjacent_day_penalty(ctx, pair.first_requirement_id, pair.second_requirement_id, weights.a)
        _add_gap_days(ctx, pair, exams)

    for group in ctx.data.shared_exam_groups:
        _add_shared_start(ctx, group)

    if ctx.exam_vars:
        _add_session_load_balance(ctx, _total_students(ctx), weights.b)
        _add_day_load_balance(ctx, _total_students(ctx), weights.e)
        _add_big_exam_morning_penalty(ctx, weights.c)
