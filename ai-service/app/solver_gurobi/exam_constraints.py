"""Exam rules of the Gurobi model (same rules as app/solver/exam_constraints.py).

Hard: H1-H4, H6-H9.
Soft, in strict priority order S-a > S-d > S-b > S-e > S-c:
  S-a  proper + proper pair not on adjacent calendar days
  S-d  repeat-student (NO_TIME_OVERLAP) pair not on the same day
  S-b  balance the number of students per session
  S-e  balance the number of students per exam day
  S-c  big exams in the morning session
"""

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_input import ConflictPair, ConflictType, Exam
from app.solver.exam_constraints import _big_exams, _is_repeat_pair, _total_students
from app.solver_gurobi.model import GurobiModel


# ---------- Variables ----------


def add_exam_variables(gm: GurobiModel) -> None:
    """x per valid start, plus the day and session expressions built from it."""
    ctx = gm.ctx
    days: dict[tuple[int, int], list] = {}
    sessions: dict[tuple[int, int], list] = {}
    for rid, exam_vars in ctx.exam_vars.items():
        for p, part in exam_vars.parts.items():
            for s in part.starts:
                var = gm.model.addVar(vtype=GRB.BINARY, name=f"x_{rid}_{p}_{s}")
                gm.x[rid, p, s] = var
                sessions.setdefault((rid, ctx.session_of[s]), []).append(var)
                # Both parts of a split exam are on the same day, so part 1 gives the day.
                if p == 1:
                    days.setdefault((rid, ctx.day_index[s]), []).append(var)
    gm.day = {key: gp.quicksum(vars_) for key, vars_ in days.items()}
    gm.session = {key: gp.quicksum(vars_) for key, vars_ in sessions.items()}
    for rid, d in sorted(days):
        gm.days_of.setdefault(rid, []).append(d)
    for rid, session in sorted(sessions):
        gm.sessions_of.setdefault(rid, []).append(session)


# ---------- Hard rules ----------


def _at_most_one(gm: GurobiModel, first: gp.LinExpr, second: gp.LinExpr) -> None:
    gm.model.addConstr(first + second <= 1)


def _add_start(gm: GurobiModel) -> None:
    """H1: every part starts exactly once."""
    for rid, exam_vars in gm.ctx.exam_vars.items():
        for p, part in exam_vars.parts.items():
            gm.model.addConstr(gp.quicksum(gm.x[rid, p, s] for s in part.starts) == 1)


def _add_split_link(gm: GurobiModel) -> None:
    """H4: part 2 of a split exam is on the same day as part 1."""
    ctx = gm.ctx
    for rid, exam_vars in ctx.exam_vars.items():
        if not exam_vars.is_split:
            continue
        on_day: dict[tuple[int, int], list] = {}
        for p in (1, 2):
            for s in exam_vars.parts[p].starts:
                on_day.setdefault((p, ctx.day_index[s]), []).append(gm.x[rid, p, s])
        for d in {d for _, d in on_day}:
            gm.model.addConstr(gp.quicksum(on_day.get((1, d), [])) == gp.quicksum(on_day.get((2, d), [])))


def _add_different_day(gm: GurobiModel, a: int, b: int) -> None:
    """H7 (and H6 with a split exam): the exams are on different days."""
    for d in set(gm.days_of[a]) & set(gm.days_of[b]):
        _at_most_one(gm, gm.day[a, d], gm.day[b, d])


def _add_no_time_overlap(gm: GurobiModel, a: int, b: int) -> None:
    """H6: not in the same session; a split exam blocks its whole day."""
    if gm.ctx.exam_vars[a].is_split or gm.ctx.exam_vars[b].is_split:
        _add_different_day(gm, a, b)
        return
    for session in set(gm.sessions_of[a]) & set(gm.sessions_of[b]):
        _at_most_one(gm, gm.session[a, session], gm.session[b, session])


def _add_gap(gm: GurobiModel, earlier: int, later: int, gap: int) -> None:
    """H8: exam `earlier` is not in the `gap` calendar days before exam `later`."""
    if gap <= 0:
        return
    for later_day in gm.days_of[later]:
        for earlier_day in gm.days_of[earlier]:
            if later_day - gap <= earlier_day <= later_day - 1:
                _at_most_one(gm, gm.day[earlier, earlier_day], gm.day[later, later_day])


def _add_gap_days(gm: GurobiModel, pair: ConflictPair, exams: dict[int, Exam]) -> None:
    """H8 in both directions, only for the side with proper students."""
    first, second = pair.first_requirement_id, pair.second_requirement_id
    if pair.first_has_proper_students:
        _add_gap(gm, earlier=first, later=second, gap=exams[second].exam_gap_days)
    if pair.second_has_proper_students:
        _add_gap(gm, earlier=second, later=first, gap=exams[first].exam_gap_days)


def _add_shared_start(gm: GurobiModel, requirement_ids: list[int]) -> None:
    """H9: all exams of a shared group start in the same slot; with a split exam, its evening part."""
    # (exam, last part): part 2 for the split exam, part 1 for every other exam.
    members = [(rid, max(gm.ctx.exam_vars[rid].parts)) for rid in requirement_ids if rid in gm.ctx.exam_vars]
    for other, q in members[1:]:
        first, p = members[0]
        starts = set(gm.ctx.exam_vars[first].parts[p].starts) | set(gm.ctx.exam_vars[other].parts[q].starts)
        for s in starts:
            # A start one member cannot use counts as 0.
            gm.model.addConstr(gm.x.get((first, p, s), 0) == gm.x.get((other, q, s), 0))

# ---------- Soft rules ----------


def _adjacent_day_penalty(gm: GurobiModel) -> gp.LinExpr:
    """S-a: proper + proper (DIFFERENT_DAY) pairs on adjacent calendar days."""
    model, terms = gm.model, []
    for pair in gm.ctx.data.conflict_pairs:
        first, second = pair.first_requirement_id, pair.second_requirement_id
        if pair.conflict_type != ConflictType.DIFFERENT_DAY or first not in gm.days_of or second not in gm.days_of:
            continue
        plus = model.addVar(vtype=GRB.BINARY, name=f"adjacent_{first}_{second}_plus")
        minus = model.addVar(vtype=GRB.BINARY, name=f"adjacent_{first}_{second}_minus")
        for d in gm.days_of[second]:
            if (first, d + 1) in gm.day:
                model.addConstr(plus >= gm.day[first, d + 1] + gm.day[second, d] - 1)
        for d in gm.days_of[first]:
            if (second, d + 1) in gm.day:
                model.addConstr(minus >= gm.day[first, d] + gm.day[second, d + 1] - 1)
        terms += [plus, minus]
    return gp.quicksum(terms)


def _same_day_repeat_penalty(gm: GurobiModel) -> gp.LinExpr:
    """S-d: repeat-student (NO_TIME_OVERLAP) pairs on the same day."""
    model, terms = gm.model, []
    for pair in gm.ctx.data.conflict_pairs:
        if not _is_repeat_pair(gm.ctx, pair):
            continue
        a, b = pair.first_requirement_id, pair.second_requirement_id
        penalty = model.addVar(vtype=GRB.BINARY, name=f"same_day_{a}_{b}")
        for d in set(gm.days_of[a]) & set(gm.days_of[b]):
            model.addConstr(penalty >= gm.day[a, d] + gm.day[b, d] - 1)
        terms.append(penalty)
    return gp.quicksum(terms)


def _loads(gm: GurobiModel, key_of) -> dict[int, gp.LinExpr]:
    """Students per key (session or day): sum of part.student_count * x."""
    loads: dict[int, list] = {}
    for (rid, p, s), x in gm.x.items():
        loads.setdefault(key_of(s), []).append(gm.ctx.exam_vars[rid].parts[p].student_count * x)
    return {key: gp.quicksum(terms) for key, terms in loads.items()}


def _session_load_balance(gm: GurobiModel, total: int) -> gp.LinExpr:
    """S-b: the busiest session."""
    max_load = gm.model.addVar(vtype=GRB.INTEGER, ub=total, name="max_session_load")
    for load in _loads(gm, lambda s: gm.ctx.session_of[s]).values():
        gm.model.addConstr(max_load >= load)
    return gp.LinExpr(max_load)


def _day_load_balance(gm: GurobiModel, total: int) -> gp.LinExpr:
    """S-e: busiest day minus quietest day (only dates with timeslots; needs at least 2)."""
    days = sorted(set(gm.ctx.day_index.values()))
    if len(days) < 2:
        return gp.LinExpr()
    loads = _loads(gm, lambda s: gm.ctx.day_index[s])
    max_day = gm.model.addVar(vtype=GRB.INTEGER, ub=total, name="max_day_load")
    min_day = gm.model.addVar(vtype=GRB.INTEGER, ub=total, name="min_day_load")
    for d in days:
        load = loads.get(d, gp.LinExpr())
        gm.model.addConstr(max_day >= load)
        gm.model.addConstr(min_day <= load)
    return max_day - min_day


def _big_exam_morning_penalty(gm: GurobiModel) -> gp.LinExpr:
    """S-c: big exams (not split) starting in a session that is not the first of its date."""
    ctx = gm.ctx
    first_session_of_date: dict = {}
    for number, session in enumerate(ctx.sessions):
        first_session_of_date.setdefault(session[0].date, number)
    big = {id(exam_vars) for exam_vars in _big_exams(ctx)}
    terms = [
        x for (rid, p, s), x in gm.x.items()
        if p == 1 and id(ctx.exam_vars[rid]) in big
        and ctx.session_of[s] != first_session_of_date[ctx.slot_by_id[s].date]
    ]
    return gp.quicksum(terms)


# ---------- Rules ----------


def add_exam_constraints(gm: GurobiModel) -> None:
    """Adds H1, H4, H6, H7, H8, H9 and stores the S-a / S-d / S-b / S-e / S-c penalties in gm.soft."""
    exams = {exam.requirement_id: exam for exam in gm.ctx.data.exams}
    _add_start(gm)
    _add_split_link(gm)
    for pair in gm.ctx.data.conflict_pairs:
        a, b = pair.first_requirement_id, pair.second_requirement_id
        if a not in gm.ctx.exam_vars or b not in gm.ctx.exam_vars:
            continue
        if pair.conflict_type == ConflictType.NO_TIME_OVERLAP:
            _add_no_time_overlap(gm, a, b)
        else:
            _add_different_day(gm, a, b)
        _add_gap_days(gm, pair, exams)
    for group in gm.ctx.data.shared_exam_groups:
        _add_shared_start(gm, group.requirement_ids)

    total = _total_students(gm.ctx)
    gm.soft.update({
        "a": _adjacent_day_penalty(gm),
        "d": _same_day_repeat_penalty(gm),
        "b": _session_load_balance(gm, total),
        "e": _day_load_balance(gm, total),
        "c": _big_exam_morning_penalty(gm),
    })
