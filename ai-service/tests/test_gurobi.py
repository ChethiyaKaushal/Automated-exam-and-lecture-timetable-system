"""Tests for the Gurobi version of the solver: same rules and output contract as CP-SAT."""

import importlib
import random
from datetime import date

import pytest

gp = pytest.importorskip("gurobipy")

import test_exam_constraints as ec  # noqa: E402  (exam-rule input helpers with morning_only)
from test_solve import (  # noqa: E402
    D1,
    D2,
    DO1,
    DO2,
    DRAWING_OFFICES,
    NCC,
    by_id,
    codes,
    conflict,
    exam,
    make_input,
    small_input,
    venue,
    venues_of,
)

from app.schemas import SolverInput, SolverOutput  # noqa: E402
from app.schemas.solver_output import DiagnosticCode, SolveStatus  # noqa: E402
from app.solver import build_context, solve  # noqa: E402
from app.solver_gurobi import solve_gurobi  # noqa: E402
from app.solver_gurobi.model import prepare_context  # noqa: E402

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


# ---------- Helpers ----------


def valid(output: SolverOutput) -> SolverOutput:
    SolverOutput.model_validate(output.model_dump(by_alias=True))
    return output


def loads(data: SolverInput, output: SolverOutput) -> tuple[dict[int, int], dict[int, int]]:
    """Students per session and per calendar day, from the output."""
    ctx = build_context(data)
    sessions: dict[int, int] = {}
    days: dict[int, int] = {}
    for a in output.assignments:
        session, day = ctx.session_of[a.start_timeslot_id], ctx.day_index[a.start_timeslot_id]
        sessions[session] = sessions.get(session, 0) + a.student_count
        days[day] = days.get(day, 0) + a.student_count
    return sessions, days


def adjacent_proper_pairs(data: SolverInput, output: SolverOutput) -> int:
    """S-a count: DIFFERENT_DAY pairs on adjacent calendar days."""
    dates = {a.requirement_id: a.date for a in output.assignments}
    return sum(
        1 for pair in data.conflict_pairs
        if pair.conflict_type.value == "DIFFERENT_DAY"
        and pair.first_requirement_id in dates and pair.second_requirement_id in dates
        and abs((dates[pair.first_requirement_id] - dates[pair.second_requirement_id]).days) == 1
    )


# ---------- Solved ----------


def test_small_input_solves():
    output = valid(solve_gurobi(small_input(), 10))

    assert output.status in SOLVED
    assert output.unscheduled == []
    assert output.diagnostics == []
    assert sorted(a.requirement_id for a in output.assignments) == [101, 102, 103, 104, 105]


def test_small_input_weighted_matches_cp_sat_objective():
    gurobi = valid(solve_gurobi(small_input(), 10, weighted=True))
    cp_sat = solve(small_input(), 10)

    assert gurobi.status == cp_sat.status == SolveStatus.OPTIMAL
    assert gurobi.stats.objective_value == pytest.approx(cp_sat.stats.objective_value)


def test_times_slots_and_venue_totals():
    data = small_input()
    output = valid(solve_gurobi(data, 10))
    minutes = {e.requirement_id: e.duration_minutes for e in data.exams}

    for a in output.assignments:
        start = a.start_time.hour * 60 + a.start_time.minute
        end = a.end_time.hour * 60 + a.end_time.minute
        assert end - start == minutes[a.requirement_id]
        assert a.timeslot_ids[0] == a.start_timeslot_id
        assert sum(v.allocated_count for v in a.venues) == a.student_count


def test_165_minute_exam_ends_inside_its_last_slot():
    output = valid(solve_gurobi(make_input([D1], [exam(1, duration=165)]), 10))

    assignment = output.assignments[0]
    assert len(assignment.timeslot_ids) == 6
    assert f"{assignment.end_time:%H:%M}" in ("11:45", "16:15")


def test_different_day_pair_on_different_dates():
    data = make_input([D1, D2], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    assignments = by_id(valid(solve_gurobi(data, 10)))

    assert assignments[1].date != assignments[2].date


def test_no_time_overlap_pair_shares_no_slots():
    data = make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")])
    assignments = by_id(valid(solve_gurobi(data, 10)))

    assert not set(assignments[1].timeslot_ids) & set(assignments[2].timeslot_ids)


def test_split_drawing_exam_gives_two_parts():
    data = make_input(
        [D1],
        [exam(1, students=546, venue_type="DRAWING_OFFICE", groups={10: 300, 11: 246})],
        venues=[venue(1, 145, "DRAWING_OFFICE"), venue(2, 145, "DRAWING_OFFICE")],
    )
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    part1, part2 = output.assignments
    assert (part1.requirement_id, part1.part, part1.student_count) == (1, 1, 290)
    assert (part2.requirement_id, part2.part, part2.student_count) == (1, 2, 256)
    assert part1.date == part2.date
    assert part1.end_time <= part2.start_time


def test_prepare_context_runs_once_per_solve(monkeypatch):
    solve_module = importlib.import_module("app.solver_gurobi.solve")
    calls = []

    def counting(data):
        calls.append(1)
        return prepare_context(data)

    monkeypatch.setattr(solve_module, "prepare_context", counting)
    output = valid(solve_gurobi(small_input(), 10))

    assert output.status in SOLVED
    assert calls == [1]


# ---------- Precheck failures and infeasible inputs ----------


def test_one_precheck_failure_is_unscheduled():
    exams = [exam(1, duration=300)] + [exam(rid) for rid in range(2, 21)]
    output = valid(solve_gurobi(make_input([D1, D2], exams), 30))

    assert output.status in SOLVED
    assert [u.requirement_id for u in output.unscheduled] == [1]
    assert DiagnosticCode.PARTIAL_SCHEDULE in codes(output)
    assert sorted(a.requirement_id for a in output.assignments) == list(range(2, 21))


def test_too_many_precheck_failures_is_infeasible():
    exams = [exam(1, duration=300), exam(2, duration=300)] + [exam(rid) for rid in range(3, 21)]
    output = solve_gurobi(make_input([D1, D2], exams), 10)

    assert output.status == SolveStatus.INFEASIBLE
    assert output.assignments == []
    assert DiagnosticCode.NO_SOLUTION_FOUND in codes(output)
    assert output.stats.solve_time_seconds == 0.0


def test_every_exam_fails_the_precheck():
    output = solve_gurobi(make_input([D1], [exam(1, duration=300)]), 10)

    assert output.status == SolveStatus.INFEASIBLE
    assert codes(output) == [DiagnosticCode.EXAM_LONGER_THAN_SESSION]


def test_impossible_input_is_infeasible():
    data = make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    output = solve_gurobi(data, 10)

    assert output.status == SolveStatus.INFEASIBLE
    reason = next(d for d in output.diagnostics if d.code == DiagnosticCode.NO_SOLUTION_FOUND)
    assert reason.details == {"examCount": 2, "availableDays": 1}


# ---------- V-4: fixed venues are reserved on their exam's day ----------


def test_untyped_exam_uses_drawing_office_on_another_day():
    lt = venue(4, 80, "LECTURE_THEATRE")
    data = make_input([D1, D2], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 400)],
                      venues=[DO1, DO2, NCC, lt])
    output = valid(solve_gurobi(data, 10))
    assignments = by_id(output)

    assert assignments[1].date != assignments[2].date
    assert venues_of(output, 2) & DRAWING_OFFICES


def test_drawing_exam_uses_one_office_and_frees_the_other():
    data = make_input([D1], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 250)], venues=[DO1, DO2, NCC])
    output = valid(solve_gurobi(data, 10))

    drawing = venues_of(output, 1)
    assert len(drawing) == 1
    assert venues_of(output, 2) & DRAWING_OFFICES == DRAWING_OFFICES - drawing


def test_untyped_exam_too_big_without_drawing_offices_is_infeasible():
    data = make_input([D1], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 300)], venues=[DO1, DO2, NCC])

    assert solve_gurobi(data, 10).status == SolveStatus.INFEASIBLE


def test_split_drawing_exam_keeps_both_offices_for_its_day():
    data = make_input(
        [D1],
        [exam(1, 400, venue_type="DRAWING_OFFICE", groups={10: 200, 11: 200}), exam(2, 100)],
        venues=[DO1, DO2, NCC],
    )
    output = valid(solve_gurobi(data, 10))

    assert sorted(a.part for a in output.assignments if a.requirement_id == 1) == [1, 2]
    assert venues_of(output, 2) == {3}


def test_untyped_exam_avoids_reserved_office_in_both_sessions():
    data = make_input([D1], [exam(1, 250, venue_type="DRAWING_OFFICE"), exam(2, 60)], venues=[DO1, DO2, NCC])
    output = valid(solve_gurobi(data, 10))

    assert venues_of(output, 1) == DRAWING_OFFICES
    assert not venues_of(output, 2) & DRAWING_OFFICES


# ---------- Priority (hierarchical mode) ----------


def test_priority_sb_over_se():
    # Same input as test_exam_constraints: busiest session 200 wins over even days (300 / 300).
    data = ec.make_input([ec.D1, ec.D2], [ec.exam(rid) for rid in range(1, 7)], morning_only=[ec.D2])
    output = valid(solve_gurobi(data, 10))
    sessions, days = loads(data, output)

    assert output.status == SolveStatus.OPTIMAL
    assert max(sessions.values()) == 200
    assert days == {0: 400, 1: 200}


def test_priority_sa_over_se():
    # Same input as test_exam_constraints: the proper pair keeps its free day, D2 stays empty.
    data = ec.make_input(
        [ec.D1, ec.D2, ec.D3],
        [ec.exam(1), ec.exam(2), ec.exam(3, minutes=240)],
        conflicts=[ec.conflict(1, 2, "DIFFERENT_DAY")],
        morning_only=[ec.D2],
    )
    output = valid(solve_gurobi(data, 10))
    assignments = by_id(output)
    _, days = loads(data, output)

    assert output.status == SolveStatus.OPTIMAL
    assert abs((assignments[1].date - assignments[2].date).days) == 2
    assert 1 not in days


# ---------- H8: gap days (same inputs as test_exam_constraints) ----------
# Exam 2 (X) is 240 minutes, so it can only be on a date with an evening session.


def day_of(data: SolverInput, output: SolverOutput, rid: int) -> int:
    """Calendar day of the exam, counted from the first date with timeslots."""
    first = min(slot.date for slot in data.timeslots)
    return (by_id(output)[rid].date - first).days


def test_h8_gap_keeps_proper_exam_out_of_the_days_before():
    data = ec.make_input(
        [ec.D1, ec.D2, ec.D3, ec.D4],
        [ec.exam(1), ec.exam(2, minutes=240, gap=2)],
        conflicts=[ec.conflict(1, 2, "DIFFERENT_DAY", first_proper=True)],
        morning_only=[ec.D1, ec.D2, ec.D4],
    )
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    assert day_of(data, output, 2) == 2
    assert day_of(data, output, 1) == 3


def test_h8_gap_on_the_first_exam_limits_the_second():
    data = ec.make_input(
        [ec.D1, ec.D2, ec.D3, ec.D4],
        [ec.exam(1, minutes=240, gap=2), ec.exam(2)],
        conflicts=[ec.conflict(1, 2, "DIFFERENT_DAY", second_proper=True)],
        morning_only=[ec.D1, ec.D2, ec.D4],
    )
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    assert day_of(data, output, 1) == 2
    assert day_of(data, output, 2) == 3


@pytest.mark.parametrize("first_proper, expected", [(False, SOLVED), (True, (SolveStatus.INFEASIBLE,))])
def test_h8_repeat_only_side_is_not_limited(first_proper, expected):
    data = ec.make_input(
        [ec.D1, ec.D2, ec.D3],
        [ec.exam(1), ec.exam(2, minutes=240, gap=2)],
        conflicts=[ec.conflict(1, 2, "DIFFERENT_DAY", first_proper=first_proper)],
        morning_only=[ec.D1, ec.D2],
    )
    output = solve_gurobi(data, 10)

    assert output.status in expected
    if output.status in SOLVED:
        assert day_of(data, valid(output), 1) in (0, 1)


@pytest.mark.parametrize("gap, expected", [(1, SOLVED), (2, (SolveStatus.INFEASIBLE,))])
def test_h8_sunday_counts_inside_the_gap(gap, expected):
    assert date.fromisoformat(ec.SATURDAY).weekday() == 5
    assert date.fromisoformat(ec.MONDAY).weekday() == 0
    data = ec.make_input(
        [ec.SATURDAY, ec.MONDAY],
        [ec.exam(1), ec.exam(2, minutes=240, gap=gap)],
        conflicts=[ec.conflict(1, 2, "DIFFERENT_DAY", first_proper=True)],
        morning_only=[ec.SATURDAY],
    )
    output = solve_gurobi(data, 10)

    assert output.status in expected
    if output.status in SOLVED:
        assert day_of(data, valid(output), 1) == 0
        assert day_of(data, output, 2) == 2


# ---------- Cross-check with CP-SAT ----------


def random_input(rng: random.Random) -> SolverInput:
    dates = ["2026-12-01", "2026-12-02", "2026-12-03"][: rng.randint(2, 3)]
    count = rng.randint(4, 8)
    exams = [exam(rid, students=rng.choice([30, 60, 90, 120])) for rid in range(1, count + 1)]
    for e in exams:  # some exams need 1-2 free days before them (H8)
        e["examGapDays"] = rng.choice([0, 0, 1, 2])
    venues = [venue(vid, rng.choice([150, 250, 400])) for vid in range(1, rng.randint(1, 2) + 1)]
    pairs = {}
    for _ in range(rng.randint(2, 2 * count)):  # many pairs, so some cases are infeasible
        a, b = sorted(rng.sample(range(1, count + 1), 2))
        pairs[a, b] = rng.choice(["DIFFERENT_DAY", "NO_TIME_OVERLAP"])
    conflicts = [conflict(a, b, kind) for (a, b), kind in sorted(pairs.items())]
    return make_input(dates, exams, venues=venues, conflicts=conflicts)


def test_cross_check_with_cp_sat():
    rng = random.Random(2026)
    for case in range(20):
        data = random_input(rng)
        cp_sat = solve(data, 10)
        gurobi = valid(solve_gurobi(data, 10))

        assert (cp_sat.status in SOLVED) == (gurobi.status in SOLVED), f"case {case}"
        if cp_sat.status == gurobi.status == SolveStatus.OPTIMAL:
            assert adjacent_proper_pairs(data, cp_sat) == adjacent_proper_pairs(data, gurobi), f"case {case}"
