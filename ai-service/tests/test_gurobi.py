"""Tests for the Gurobi version of the solver: same rules and output contract as CP-SAT."""

import importlib
import random
from datetime import date

import pytest

gp = pytest.importorskip("gurobipy")

import test_exam_constraints as ec  # noqa: E402  (exam-rule input helpers with morning_only)
import test_venue_constraints as vc  # noqa: E402  (one-session input helpers with venue priority)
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
from app.solver_gurobi.build import PRIORITY, build_timetable_model, set_level_time_limits  # noqa: E402
from app.solver_gurobi.model import create_env, prepare_context  # noqa: E402
from app.solver_gurobi.solve import stage_time_limits  # noqa: E402
from app.solver_gurobi.venue_constraints import _venues_needed  # noqa: E402
from app.workflow.tools import check_timetable  # noqa: E402

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


# ---------- Helpers ----------


def valid(output: SolverOutput) -> SolverOutput:
    SolverOutput.model_validate(output.model_dump(by_alias=True))
    return output


def assert_seating(data: SolverInput, output: SolverOutput) -> None:
    """Independent hard-rule check of the venues: every student seated, groups add up, no venue over its
    capacity in any slot, no venue used in a slot where it is unavailable."""
    venues = {v.venue_id: v for v in data.venues}
    groups = {(e.requirement_id, g.group_id): g.student_count for e in data.exams for g in e.groups}
    seated_groups: dict[tuple[int, int], int] = {}
    in_slot: dict[tuple[int, int], int] = {}
    for a in output.assignments:
        assert sum(v.allocated_count for v in a.venues) == a.student_count
        for v in a.venues:
            assert sum(g.allocated_count for g in v.groups) == v.allocated_count
            assert not set(a.timeslot_ids) & set(venues[v.venue_id].unavailable_timeslot_ids)
            for g in v.groups:
                key = (a.requirement_id, g.group_id)
                seated_groups[key] = seated_groups.get(key, 0) + g.allocated_count
            for t in a.timeslot_ids:
                in_slot[v.venue_id, t] = in_slot.get((v.venue_id, t), 0) + v.allocated_count
    scheduled = {a.requirement_id for a in output.assignments}
    assert seated_groups == {key: n for key, n in groups.items() if key[0] in scheduled}
    assert all(n <= venues[v].exam_capacity for (v, _), n in in_slot.items())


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

@pytest.mark.parametrize("solver", [solve, solve_gurobi])
def test_small_exam_of_a_shared_paper_sits_with_the_evening_part(solver):
        data = ec.split_paper(34)  # 256 + 34 = 290 seats
        output = valid(solver(data, 10))

        assert output.status in SOLVED
        parts = {(a.requirement_id, a.part): a for a in output.assignments}
        assert {key: a.student_count for key, a in parts.items()} == {(1, 1): 290, (1, 2): 256, (2, 1): 34}
        assert parts[2, 1].start_timeslot_id == parts[1, 2].start_timeslot_id
        assert {v.venue_id for a in output.assignments for v in a.venues} == {1, 2}
        assert check_timetable(data, output) == []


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


# ---------- Time limit per objective level ----------


def level_time_limits(weighted: bool, total: float) -> tuple[int, list[float]]:
    """Builds the small input's model, sets the level limits and reads them back."""
    env = create_env()
    gm = build_timetable_model(prepare_context(small_input()), env, weighted)
    try:
        set_level_time_limits(gm, total)
        levels = [key for key in PRIORITY if key in gm.soft]
        count = gm.model.NumObj
        limits = [gm.model.getMultiobjEnv(i).getParam("TimeLimit") for i in range(len(levels))]
        return count, limits
    finally:
        gm.model.discardMultiobjEnvs()
        gm.model.dispose()
        env.dispose()


def test_every_level_gets_a_share_of_the_time_limit():
    count, limits = level_time_limits(weighted=False, total=60)

    assert count == len(limits) == len(PRIORITY) == 5  # S-a..S-c; the venues are stage 2
    assert all(limit >= 1 for limit in limits)
    assert sum(limits) == pytest.approx(60)
    assert limits[0] == pytest.approx(0.35 * 60)  # S-a has the largest share


def test_weighted_mode_has_no_level_limits():
    count, limits = level_time_limits(weighted=True, total=60)

    assert count == 1
    # The default TimeLimit (infinity) is untouched.
    assert all(limit > 1e30 for limit in limits)


# ---------- Time limit split between the two stages (no Gurobi model needed) ----------


@pytest.mark.parametrize("limit, sessions, stage_one, stage_two", [
    (120, 38, 102, 18),   # the STAGE_ONE_SHARE rest
    (10, 38, 5, 5),       # 38 x 0.2 s would be 7.6 s: capped at half of the limit
    (120, 200, 80, 40),   # 200 x 0.2 s
])
def test_stage_time_limits(limit, sessions, stage_one, stage_two):
    first, second = stage_time_limits(limit, sessions)

    assert first == pytest.approx(stage_one)
    assert second == pytest.approx(stage_two)
    assert first + second == pytest.approx(limit)


# ---------- Precheck failures and infeasible inputs ----------


def test_one_precheck_failure_is_unscheduled():
    exams = [exam(1, duration=300)] + [exam(rid) for rid in range(2, 21)]
    # 19 exams in 4 sessions: stage-1 rule 4 needs at least 5 venues per session.
    halls = [venue(vid, 1000) for vid in range(1, 6)]
    output = valid(solve_gurobi(make_input([D1, D2], exams, venues=halls), 30))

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


# ---------- Two stages: capacity per slot, then venues per session ----------


def test_stage_one_keeps_students_within_the_available_capacity():
    # V2 is closed in morning slot 3, so the morning seats only 100: one exam there, two in the evening.
    closed = venue(2, 100)
    closed["unavailableTimeslotIds"] = [3]
    data = make_input([D1], [exam(1, 100), exam(2, 100), exam(3, 100)], venues=[venue(1, 100), closed])
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    morning = [a for a in output.assignments if a.start_timeslot_id == 1]
    assert len(morning) == 1
    assert venues_of(output, morning[0].requirement_id) == {1}
    assert_seating(data, output)


def test_drawing_exam_keeps_its_offices_only_on_its_own_day():
    # Exam 2 (400) needs both drawing offices, so it is on the other day and uses them there.
    data = make_input(
        [D1, D2],
        [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 400), exam(3, 120)],
        venues=[DO1, DO2, NCC, venue(4, 150)],
    )
    output = valid(solve_gurobi(data, 10))
    assignments = by_id(output)

    assert output.status in SOLVED
    drawing = venues_of(output, 1)
    assert drawing and drawing <= DRAWING_OFFICES
    for a in output.assignments:
        if a.requirement_id != 1 and a.date == assignments[1].date:
            assert not {v.venue_id for v in a.venues} & drawing
    assert assignments[2].date != assignments[1].date
    assert venues_of(output, 2) & DRAWING_OFFICES
    assert_seating(data, output)


def test_big_session_splits_the_exam_over_venues():
    data = make_input([D1], [exam(1, 220, groups={10: 120, 11: 100})], venues=[venue(1, 150), venue(2, 150)])
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    (assignment,) = output.assignments
    assert len(assignment.venues) == 2
    assert_seating(data, output)


def test_r7_batch_keeps_its_venue_over_two_sessions():
    # Batch 7 sits exams 1 and 2 (NO_TIME_OVERLAP, so two sessions). V1 and V2 cost the same; R7 keeps it.
    data = make_input(
        [D1],
        [exam(1, 60, groups={7: 60}), exam(2, 60, groups={7: 60})],
        venues=[venue(1, 100), venue(2, 100)],
        conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")],
    )
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    assert venues_of(output, 1) == venues_of(output, 2)
    assert len(venues_of(output, 1)) == 1
    assert_seating(data, output)


# ---------- Stage-2 venue soft rules R1..R7 (one session, inputs from test_venue_constraints) ----------
# The venues get priority=1 explicitly: the helper's default (LECTURE_HALL = 5) would make them reserve
# venues (P3), and the reserve cost would hide the rule under test.


def solve_one_session(exams: list[dict], venues: list[dict], shared: list[list[int]] = ()) -> SolverOutput:
    data = vc.make_input(exams, venues)
    if shared:
        raw = data.model_dump(by_alias=True, mode="json")
        raw["sharedExamGroups"] = [{"requirementIds": ids} for ids in shared]
        data = SolverInput.model_validate(raw)
    output = valid(solve_gurobi(data, 10))
    assert output.status in SOLVED
    assert_seating(data, output)
    return output


def test_r1_big_exam_gets_the_best_venue():
    output = solve_one_session([vc.exam(1, {10: 200}), vc.exam(2, {20: 50})],
                               [vc.venue(1, 200, priority=1), vc.venue(2, 200, priority=2)])
    assert vc.venues_of(output, 1) == [1]
    assert vc.venues_of(output, 2) == [2]

def test_p1_main_venues_are_used_before_a_better_fitting_venue():
    output = solve_one_session(
        [vc.exam(1, {10: 100}), vc.exam(2, {20: 49})],
        [vc.venue(1, 145, priority=1), vc.venue(2, 145, priority=1), vc.venue(3, 100, priority=2),
         vc.venue(4, 50, priority=2)],
    )
    assert {v for rid in (1, 2) for v in vc.venues_of(output, rid)} == {1, 2}



def test_r3_smallest_venue_that_fits():
    output = solve_one_session([vc.exam(1, {10: 40})], [vc.venue(1, 140, priority=1), vc.venue(2, 45, priority=1)])
    assert vc.venues_of(output, 1) == [2]


def test_r4_at_most_one_venue_is_not_full():
    output = solve_one_session(
        [vc.exam(1, {10: 200})],
        [vc.venue(1, 145, priority=1), vc.venue(2, 140, priority=1), vc.venue(3, 80, priority=1)],
    )
    capacity = {1: 145, 2: 140, 3: 80}
    (assignment,) = output.assignments
    not_full = [v for v in assignment.venues if v.allocated_count < min(capacity[v.venue_id], 200)]
    assert len(assignment.venues) == 2
    assert len(not_full) <= 1


def test_r5_shared_exams_sit_together():
    output = solve_one_session([vc.exam(1, {10: 120}), vc.exam(2, {20: 5})],
                               [vc.venue(1, 130, priority=1), vc.venue(2, 40, priority=1)], shared=[[1, 2]])
    assert vc.venues_of(output, 1) == vc.venues_of(output, 2) == [1]


def test_r6_small_exams_use_free_seats_of_an_open_venue():
    output = solve_one_session(
        [vc.exam(1, {10: 100}), vc.exam(2, {20: 3}), vc.exam(3, {30: 5}), vc.exam(4, {40: 8})],
        [vc.venue(1, 140, priority=1), vc.venue(2, 40, priority=1), vc.venue(3, 40, priority=1)],
    )
    assert all(vc.venues_of(output, rid) == [1] for rid in (1, 2, 3, 4))


def allocations(output: SolverOutput) -> dict[int, dict[int, int]]:
    """venue_id -> {requirement_id: students} over all parts (one session in these tests)."""
    result: dict[int, dict[int, int]] = {}
    for a in output.assignments:
        for v in a.venues:
            result.setdefault(v.venue_id, {})[a.requirement_id] = v.allocated_count
    return result


def test_rule_a_big_exams_get_a_venue_each():
    output = solve_one_session([vc.exam(1, {10: 101}), vc.exam(2, {20: 74}), vc.exam(3, {30: 46})],
                               [vc.venue(1, 145, priority=1), vc.venue(2, 140, priority=1),
                                vc.venue(3, 130, priority=1), vc.venue(4, 80, priority=1)])
    for exams_here in allocations(output).values():
        assert sum(1 for n in exams_here.values() if n > 0) == 1


def test_rule_a_shared_versions_may_share_a_venue():
    output = solve_one_session([vc.exam(1, {10: 101}), vc.exam(2, {20: 46})],
                               [vc.venue(1, 150, priority=1), vc.venue(2, 80, priority=1)], shared=[[1, 2]])
    assert vc.venues_of(output, 1) == vc.venues_of(output, 2) == [1]


def test_rule_a_small_exams_join_a_big_exam():
    output = solve_one_session([vc.exam(1, {10: 99}), vc.exam(2, {20: 18}), vc.exam(3, {30: 7})],
                               [vc.venue(1, 130, priority=1), vc.venue(2, 40, priority=1)])
    assert all(vc.venues_of(output, rid) == [1] for rid in (1, 2, 3))


def test_rule_b_better_venue_is_filled_first():
    output = solve_one_session([vc.exam(1, {10: 101})],
                               [vc.venue(1, 80, priority=1), vc.venue(2, 140, priority=2)])
    venues = allocations(output)
    if len(venues) == 2:
        assert venues[1][1] == 80

    # Equal priority: the larger venue is the better one, so it is full and the rest goes to the other.
    output = solve_one_session([vc.exam(1, {10: 200})], [vc.venue(1, 80, priority=1), vc.venue(2, 145, priority=1)])
    assert allocations(output) == {2: {1: 145}, 1: {1: 55}}


def test_r6b_small_leftover_piece_is_not_alone():
    output = solve_one_session([vc.exam(1, {10: 174}), vc.exam(2, {20: 100})],
                               [vc.venue(1, 145, priority=1), vc.venue(2, 140, priority=1),
                                vc.venue(3, 45, priority=1)])
    for exams_here in allocations(output).values():
        if len(exams_here) == 1:
            assert next(iter(exams_here.values())) > 25  # SHARED_VENUE_LIMIT
        assert len(exams_here) == 1  # Rule A: the two big exams never share


# ---------- P3 reserve venues and fill order ----------


def test_p3_reserve_venue_is_not_used_when_a_normal_one_fits():
    output = solve_one_session([vc.exam(1, {10: 60})], [vc.venue(1, 80, priority=1), vc.venue(2, 70, priority=3)])
    assert vc.venues_of(output, 1) == [1]


def test_p3_reserve_venue_loses_to_a_split_over_normal_venues():
    output = solve_one_session(
        [vc.exam(1, {10: 100})],
        [vc.venue(1, 80, priority=1), vc.venue(2, 40, priority=2), vc.venue(3, 140, priority=3)],
    )
    assert allocations(output) == {1: {1: 80}, 2: {1: 20}}


def test_p3_reserve_venue_is_used_when_it_must_be():
    output = solve_one_session([vc.exam(1, {10: 100})], [vc.venue(1, 80, priority=1), vc.venue(2, 140, priority=3)])
    assert 2 in vc.venues_of(output, 1)  # everyone seated (solve_one_session checks it), not infeasible


def test_output_venues_are_in_fill_order():
    data = vc.make_input([vc.exam(1, {10: 300})], [vc.venue(1, 40, priority=1), vc.venue(2, 145, priority=2),
                                                   vc.venue(3, 80, priority=1), vc.venue(4, 140, priority=2)])
    output = valid(solve_gurobi(data, 10))
    (assignment,) = output.assignments
    order = [v.venue_id for v in assignment.venues]
    rank = {1: (1, -40), 2: (2, -145), 3: (1, -80), 4: (2, -140)}
    assert len(order) > 1
    assert order == sorted(order, key=rank.get)


def test_one_size_limit_an_exam_of_27_is_big():
    # 27 > SHARED_VENUE_LIMIT: big, so it does not join the 100 exam (Rule A) but takes the 40 venue.
    output = solve_one_session([vc.exam(1, {10: 100}), vc.exam(2, {20: 27})],
                               [vc.venue(1, 145, priority=1), vc.venue(2, 40, priority=1)])
    assert vc.venues_of(output, 1) == [1]
    assert vc.venues_of(output, 2) == [2]


# ---------- Stage-1 rule 4: big exams fit in the number of venues ----------

DB_CAPACITIES = [145, 145, 140, 140, 80, 80, 50, 40, 40, 70]  # DO1, DO2, AUD, NCC, LT1, LT2, SR, LR1, LR2, CC


@pytest.mark.parametrize("students, expected", [(100, 1), (300, 3), (551, 4), (26, 1), (1000, None)])
def test_venues_needed(students, expected):
    assert _venues_needed(students, DB_CAPACITIES) == expected


def big_exams_per_venue(output: SolverOutput, data: SolverInput) -> list[int]:
    """Per venue and start: the number of exams with more than 25 students in it."""
    size = {e.requirement_id: e.student_count for e in data.exams}
    count: dict[tuple[int, int], int] = {}
    for a in output.assignments:
        for v in a.venues:
            if size[a.requirement_id] > 25:
                count[v.venue_id, a.start_timeslot_id] = count.get((v.venue_id, a.start_timeslot_id), 0) + 1
    return list(count.values())


def test_rule_4_big_exams_are_spread_over_sessions():
    data = vc.make_input([vc.exam(rid, {rid * 10: 30}) for rid in range(1, 11)],
                         [vc.venue(vid, 100, priority=1) for vid in range(1, 10)], days=2)
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    per_session: dict[int, int] = {}
    for a in output.assignments:
        per_session[a.start_timeslot_id] = per_session.get(a.start_timeslot_id, 0) + 1
    assert max(per_session.values()) <= 9
    assert max(big_exams_per_venue(output, data)) == 1


def test_rule_4_shared_group_is_one_unit():
    # Shared group 30 + 30 is one unit, plus exam 3: 2 units for 2 venues (3 units would be infeasible).
    output = solve_one_session([vc.exam(1, {10: 30}), vc.exam(2, {20: 30}), vc.exam(3, {30: 30})],
                               [vc.venue(1, 100, priority=1), vc.venue(2, 100, priority=1)], shared=[[1, 2]])
    assert vc.venues_of(output, 1) == vc.venues_of(output, 2)
    assert not set(vc.venues_of(output, 3)) & set(vc.venues_of(output, 1))


def drawing_day_input(untyped: int) -> SolverInput:
    """One session: a 250-student drawing exam that needs DO1 and DO2, and `untyped` exams of 100.
    The two halls seat 400, so seats are never the problem; only the venue count is."""
    exams = [vc.exam(1, {10: 250})] + [vc.exam(rid, {rid * 10: 100}) for rid in range(2, untyped + 2)]
    venues = [vc.venue(1, 145, "DRAWING_OFFICE", priority=1), vc.venue(2, 145, "DRAWING_OFFICE", priority=1),
              vc.venue(3, 200, priority=1), vc.venue(4, 200, priority=1)]
    raw = vc.make_input(exams, venues).model_dump(by_alias=True, mode="json")
    raw["exams"][0]["requiredVenueType"] = "DRAWING_OFFICE"
    raw["fixedAssignments"] = [{"requirementId": 1, "venueIds": [1, 2]}]
    return SolverInput.model_validate(raw)


def test_rule_4_drawing_day_leaves_four_minus_two_venues():
    # 4 venues - 2 reserved for the drawing exam = 2 big untyped exams on its day, not 3.
    assert solve_gurobi(drawing_day_input(3), 10).status == SolveStatus.INFEASIBLE

    data = drawing_day_input(2)
    output = valid(solve_gurobi(data, 10))
    assert output.status in SOLVED
    assert max(big_exams_per_venue(output, data)) == 1
    assert_seating(data, output)


def test_rule_4_small_exams_are_not_counted():
    data = vc.make_input(
        [vc.exam(rid, {rid * 10: 50}) for rid in range(1, 10)]
        + [vc.exam(rid, {rid * 10: 10}) for rid in range(10, 15)],
        [vc.venue(vid, 100, priority=1) for vid in range(1, 10)],
    )
    output = valid(solve_gurobi(data, 10))

    assert output.status in SOLVED
    assert len(output.assignments) == 14
    assert max(big_exams_per_venue(output, data)) == 1
    assert_seating(data, output)


def test_session_without_venue_solution_is_an_internal_error(monkeypatch):
    solve_module = importlib.import_module("app.solver_gurobi.solve")
    real = solve_module.build_session_venue_model

    def impossible(*args, **kwargs):
        sm = real(*args, **kwargs)
        sm.model.addConstr(gp.quicksum(sm.alloc.values()) <= -1)
        return sm

    monkeypatch.setattr(solve_module, "build_session_venue_model", impossible)
    output = valid(solve_gurobi(make_input([D1], [exam(1)]), 10))

    assert output.status == SolveStatus.MODEL_INVALID
    assert output.assignments == []
    (reason,) = output.diagnostics
    assert reason.code == DiagnosticCode.INTERNAL_ERROR
    assert reason.requirement_ids == [1]
    assert "session on 2026-12-01 at" in reason.message


# ---------- Priority (hierarchical mode) ----------


def test_priority_sb_over_se():
    # Same input as test_exam_constraints: busiest session 200 wins over even days (300 / 300).
    # Two halls: the answer has 2 big exams per session (stage-1 rule 4 gives each its own venue).
    halls = [ec.HALL, ec.venue(8, "LH2", "LECTURE_HALL", 1000)]
    data = ec.make_input([ec.D1, ec.D2], [ec.exam(rid) for rid in range(1, 7)], venues=halls, morning_only=[ec.D2])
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
    # One venue per exam: CP-SAT has no stage-1 rule 4, so the venue count must not decide feasibility.
    venues = [venue(vid, rng.choice([150, 250, 400])) for vid in range(1, count + 1)]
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
        if gurobi.status in SOLVED:
            assert_seating(data, gurobi)
        if cp_sat.status == gurobi.status == SolveStatus.OPTIMAL:
            assert adjacent_proper_pairs(data, cp_sat) == adjacent_proper_pairs(data, gurobi), f"case {case}"
