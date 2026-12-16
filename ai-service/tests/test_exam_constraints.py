"""Tests for the exam rules of the CP-SAT solver."""

from datetime import date

import pytest

from app.schemas.solver_input import SolverInput
from app.schemas.solver_output import DiagnosticCode, SolveStatus
from app.solver.exam_constraints import (
    SoftWeights,
    _soft_weights,
    add_exam_constraints,
    add_exam_variables,
    is_split_exam,
    precheck_exams,
    slot_index,
    valid_starts,
)
from app.solver.model import build_context, run

D1, D2, D3, D4 = "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"
SATURDAY, MONDAY = "2026-12-05", "2026-12-07"


# ---------- Helpers ----------


def slot_times(first: str, count: int) -> list[tuple[str, str]]:
    hour, minute = map(int, first.split(":"))
    start = hour * 60 + minute
    times = []
    for i in range(count):
        begin, end = start + 30 * i, start + 30 * (i + 1)
        times.append((f"{begin // 60:02d}:{begin % 60:02d}", f"{end // 60:02d}:{end % 60:02d}"))
    return times


def venue(venue_id: int, name: str, venue_type: str, capacity: int) -> dict:
    return {
        "venueId": venue_id,
        "venueName": name,
        "venueType": venue_type,
        "examCapacity": capacity,
        "priority": 1,
        "unavailableTimeslotIds": [],
    }


HALL = venue(9, "LH1", "LECTURE_HALL", 1000)
DRAWING = [venue(1, "DO1", "DRAWING_OFFICE", 145), venue(2, "DO2", "DRAWING_OFFICE", 145)]


def exam(rid, minutes=180, students=100, venue_type=None, department=None, semester=None, gap=0) -> dict:
    return {
        "requirementId": rid,
        "moduleId": rid,
        "moduleCode": f"M{rid}",
        "moduleName": f"Module {rid}",
        "curriculum": "C-23",
        "departmentId": department,
        "semesterId": semester,
        "durationMinutes": minutes,
        "examGapDays": gap,
        "requiredVenueType": venue_type,
        "studentCount": students,
        "groups": [{"groupId": rid * 10, "studentCount": students}],
    }


def conflict(first, second, conflict_type, first_proper=True, second_proper=True) -> dict:
    return {
        "firstRequirementId": first,
        "secondRequirementId": second,
        "conflictType": conflict_type,
        "firstHasProperStudents": first_proper,
        "secondHasProperStudents": second_proper,
    }


def make_input(dates, exams, *, venues=None, conflicts=(), shared=(), morning_only=()) -> SolverInput:
    """Morning 09:00-12:30 (7 slots) and evening 13:30-18:00 (9 slots) on each date."""
    timeslots = []
    for day in dates:
        sessions = [("09:00", 7)] if day in morning_only else [("09:00", 7), ("13:30", 9)]
        for first, count in sessions:
            for start, end in slot_times(first, count):
                timeslots.append(
                    {"timeslotId": len(timeslots) + 1, "date": day, "startTime": start, "endTime": end}
                )
    venues = venues or [HALL]
    # The schema requires a fixed assignment for every exam with a requiredVenueType.
    fixed = [
        {
            "requirementId": e["requirementId"],
            "venueIds": [v["venueId"] for v in venues if v["venueType"] == e["requiredVenueType"]],
        }
        for e in exams
        if e["requiredVenueType"]
    ]
    return SolverInput.model_validate({
        "periodId": 1,
        "exams": exams,
        "timeslots": timeslots,
        "venues": venues,
        "conflictPairs": list(conflicts),
        "sharedExamGroups": [{"requirementIds": list(group)} for group in shared],
        "fixedAssignments": fixed,
    })


def solve(data: SolverInput):
    ctx = build_context(data)
    diagnostics = precheck_exams(ctx)
    ctx.diagnostics += diagnostics
    add_exam_variables(ctx)
    add_exam_constraints(ctx)
    if ctx.objective_terms:
        ctx.model.minimize(sum(ctx.objective_terms))
    return ctx, diagnostics, run(ctx, 10)


def start_of(ctx, result, rid, part=1) -> int:
    starts = ctx.exam_vars[rid].parts[part].starts
    return next(slot_id for slot_id, var in starts.items() if result.solver.value(var))


def start_time(ctx, result, rid, part=1) -> str:
    return f"{ctx.slot_by_id[start_of(ctx, result, rid, part)].start_time:%H:%M}"


def day_of(ctx, result, rid) -> int:
    return result.solver.value(ctx.exam_vars[rid].day)


def session_of(ctx, result, rid, part=1) -> int:
    return result.solver.value(ctx.exam_vars[rid].parts[part].session)


SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


# ---------- H1: every part starts exactly once ----------


def test_h1_every_part_starts_once_and_links_day_session_index():
    data = make_input(
        [D1, D2],
        [exam(1), exam(2, minutes=120), exam(3, students=546, venue_type="DRAWING_OFFICE")],
        venues=DRAWING + [HALL],
    )
    ctx, diagnostics, result = solve(data)
    index = slot_index(ctx)

    assert diagnostics == []
    assert result.status in SOLVED
    assert ctx.exam_vars[3].is_split
    for exam_vars in ctx.exam_vars.values():
        for part in exam_vars.parts.values():
            chosen = [s for s, var in part.starts.items() if result.solver.value(var)]
            assert len(chosen) == 1
            start = chosen[0]
            assert result.solver.value(exam_vars.day) == ctx.day_index[start]
            assert result.solver.value(part.session) == ctx.session_of[start]
            assert result.solver.value(part.start_index) == index[start]


# ---------- H2 / H3: session starts, exam fits its session ----------


def test_h2_starts_only_at_session_start():
    data = make_input([D1, D2], [exam(1)])
    ctx, _, result = solve(data)

    times = [f"{ctx.slot_by_id[s].start_time:%H:%M}" for s in valid_starts(data.exams[0], ctx)]
    assert times == ["09:00", "13:30", "09:00", "13:30"]
    assert result.status in SOLVED
    assert start_time(ctx, result, 1) in {"09:00", "13:30"}


def test_h3_240_minute_exam_only_in_the_evening():
    data = make_input([D1, D2], [exam(1, minutes=240)])
    ctx, _, result = solve(data)

    times = [f"{ctx.slot_by_id[s].start_time:%H:%M}" for s in valid_starts(data.exams[0], ctx)]
    assert times == ["13:30", "13:30"]
    assert start_time(ctx, result, 1) == "13:30"


def test_h3_165_minute_exam_blocks_6_slots():
    data = make_input([D1], [exam(1, minutes=165)])
    ctx, _, result = solve(data)

    start = start_of(ctx, result, 1)
    covered = ctx.exam_vars[1].parts[1].covered_slots[start]
    assert len(covered) == 6
    assert covered == list(range(start, start + 6))


def test_h3_300_minute_exam_is_longer_than_every_session():
    data = make_input([D1], [exam(1, minutes=300), exam(2)])
    ctx, diagnostics, result = solve(data)

    assert len(diagnostics) == 1
    diagnostic = diagnostics[0]
    assert diagnostic.code == DiagnosticCode.EXAM_LONGER_THAN_SESSION
    assert diagnostic.requirement_ids == [1]
    assert diagnostic.details == {"examMinutes": 300, "longestSessionMinutes": 270}
    assert "M1" in diagnostic.message
    assert 1 not in ctx.exam_vars
    assert result.status in SOLVED


# ---------- H4: split drawing exams ----------


def test_h4_large_drawing_exam_is_split_morning_and_evening():
    data = make_input([D1, D2], [exam(1, students=546, venue_type="DRAWING_OFFICE")], venues=DRAWING)
    ctx, diagnostics, result = solve(data)

    assert diagnostics == []
    assert is_split_exam(data.exams[0], data)
    parts = ctx.exam_vars[1].parts
    assert parts[1].student_count == 290
    assert parts[2].student_count == 256
    assert result.status in SOLVED
    assert start_time(ctx, result, 1, part=1) == "09:00"
    assert start_time(ctx, result, 1, part=2) == "13:30"
    morning = ctx.slot_by_id[start_of(ctx, result, 1, part=1)]
    evening = ctx.slot_by_id[start_of(ctx, result, 1, part=2)]
    assert morning.date == evening.date


def test_h4_small_drawing_exam_is_not_split():
    data = make_input([D1], [exam(1, students=45, venue_type="DRAWING_OFFICE")], venues=DRAWING)
    ctx, _, result = solve(data)

    assert not is_split_exam(data.exams[0], data)
    assert list(ctx.exam_vars[1].parts) == [1]
    assert ctx.exam_vars[1].parts[1].student_count == 45
    assert result.status in SOLVED


def test_h4_non_drawing_exam_with_too_few_seats_is_not_split():
    data = make_input(
        [D1], [exam(1, students=500, venue_type="LECTURE_HALL")], venues=[venue(9, "LH1", "LECTURE_HALL", 100)]
    )
    ctx, _, _ = solve(data)

    assert not is_split_exam(data.exams[0], data)
    assert not ctx.exam_vars[1].is_split


def test_h4_drawing_exam_too_large_even_when_split():
    data = make_input([D1], [exam(1, students=700, venue_type="DRAWING_OFFICE")], venues=DRAWING)
    ctx, diagnostics, _ = solve(data)

    assert [d.code for d in diagnostics] == [DiagnosticCode.FIXED_ASSIGNMENT_INVALID]
    assert diagnostics[0].details == {"students": 700, "capacity": 290}
    assert 1 not in ctx.exam_vars


def test_h4_split_exam_without_a_day_with_two_sessions():
    data = make_input(
        [D1], [exam(1, students=546, venue_type="DRAWING_OFFICE")], venues=DRAWING, morning_only=[D1]
    )
    ctx, diagnostics, _ = solve(data)

    assert [d.code for d in diagnostics] == [DiagnosticCode.NO_VALID_START]
    assert 1 not in ctx.exam_vars


# ---------- H6: NO_TIME_OVERLAP ----------


def test_h6_no_time_overlap_uses_different_sessions():
    data = make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")])
    ctx, _, result = solve(data)

    assert result.status in SOLVED
    assert session_of(ctx, result, 1) != session_of(ctx, result, 2)


def test_h6_split_exam_blocks_the_whole_day():
    exams = [exam(1, students=546, venue_type="DRAWING_OFFICE"), exam(2)]
    conflicts = [conflict(1, 2, "NO_TIME_OVERLAP")]

    _, _, one_day = solve(make_input([D1], exams, venues=DRAWING + [HALL], conflicts=conflicts))
    assert one_day.status == SolveStatus.INFEASIBLE

    ctx, _, result = solve(make_input([D1, D2], exams, venues=DRAWING + [HALL], conflicts=conflicts))
    assert result.status in SOLVED
    assert day_of(ctx, result, 1) != day_of(ctx, result, 2)


# ---------- H7: DIFFERENT_DAY ----------


def test_h7_different_day():
    data = make_input([D1, D2], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    ctx, _, result = solve(data)

    assert result.status in SOLVED
    assert day_of(ctx, result, 1) != day_of(ctx, result, 2)


def test_h7_different_day_with_one_day_is_infeasible():
    data = make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    _, _, result = solve(data)

    assert result.status == SolveStatus.INFEASIBLE


# ---------- H8: gap days ----------
# Exam 2 (X) is 240 minutes, so it can only be on a date with an evening session.


def test_h8_gap_keeps_proper_exam_out_of_the_days_before():
    data = make_input(
        [D1, D2, D3, D4],
        [exam(1), exam(2, minutes=240, gap=2)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY", first_proper=True)],
        morning_only=[D1, D2, D4],
    )
    ctx, _, result = solve(data)

    assert result.status in SOLVED
    assert day_of(ctx, result, 2) == 2
    # Days 0 and 1 are the 2 days before X, so exam 1 must be after it.
    assert day_of(ctx, result, 1) == 3


def test_h8_gap_on_the_first_exam_limits_the_second():
    data = make_input(
        [D1, D2, D3, D4],
        [exam(1, minutes=240, gap=2), exam(2)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY", second_proper=True)],
        morning_only=[D1, D2, D4],
    )
    ctx, _, result = solve(data)

    assert result.status in SOLVED
    assert day_of(ctx, result, 1) == 2
    assert day_of(ctx, result, 2) == 3


@pytest.mark.parametrize("first_proper, expected", [(False, SOLVED), (True, (SolveStatus.INFEASIBLE,))])
def test_h8_repeat_only_side_is_not_limited(first_proper, expected):
    data = make_input(
        [D1, D2, D3],
        [exam(1), exam(2, minutes=240, gap=2)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY", first_proper=first_proper)],
        morning_only=[D1, D2],
    )
    ctx, _, result = solve(data)

    assert result.status in expected
    if result.status in SOLVED:
        assert day_of(ctx, result, 1) in (0, 1)


@pytest.mark.parametrize("gap, expected", [(1, SOLVED), (2, (SolveStatus.INFEASIBLE,))])
def test_h8_sunday_counts_inside_the_gap(gap, expected):
    assert date.fromisoformat(SATURDAY).weekday() == 5
    assert date.fromisoformat(MONDAY).weekday() == 0
    data = make_input(
        [SATURDAY, MONDAY],
        [exam(1), exam(2, minutes=240, gap=gap)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY", first_proper=True)],
        morning_only=[SATURDAY],
    )
    ctx, _, result = solve(data)

    assert result.status in expected
    if result.status in SOLVED:
        assert day_of(ctx, result, 1) == 0
        assert day_of(ctx, result, 2) == 2


# ---------- H9: shared exam groups ----------


def test_h9_shared_exams_start_in_the_same_slot():
    data = make_input([D1, D2], [exam(1), exam(2), exam(3)], shared=[(1, 2, 3)])
    ctx, _, result = solve(data)

    assert result.status in SOLVED
    assert start_of(ctx, result, 1) == start_of(ctx, result, 2) == start_of(ctx, result, 3)


def split_paper(*others: int) -> SolverInput:
    """Drawing exam 1 (546 students, 290 seats: 290 + 256) shares its paper with exams 2, 3, ..."""
    sizes = (546, *others)
    return make_input(
        [D1, D2],
        [exam(rid, students=n, venue_type="DRAWING_OFFICE") for rid, n in enumerate(sizes, start=1)],
        venues=DRAWING + [HALL],
        shared=[tuple(range(1, len(sizes) + 1))],
    )


def test_h9_small_exams_start_with_the_evening_part_of_a_split_exam():
    ctx, diagnostics, result = solve(split_paper(20, 14))  # 256 + 20 + 14 = 290: just fits

    assert diagnostics == []
    assert result.status in SOLVED
    assert start_of(ctx, result, 1, part=2) == start_of(ctx, result, 2) == start_of(ctx, result, 3)
    assert start_time(ctx, result, 2) == "13:30"


def test_h9_no_room_in_the_evening_reports_the_whole_group():
    ctx, diagnostics, _ = solve(split_paper(35))  # 256 + 35 = 291 > 290

    assert [d.code for d in diagnostics] == [DiagnosticCode.FIXED_ASSIGNMENT_INVALID]
    assert diagnostics[0].requirement_ids == [1, 2]
    assert "291 seats (256 + 35)" in diagnostics[0].message
    assert not ctx.exam_vars


def test_h9_two_split_exams_in_a_group_are_reported_once():
    ctx, diagnostics, _ = solve(split_paper(300))

    assert [d.code for d in diagnostics] == [DiagnosticCode.CONFLICTING_RULES]
    assert diagnostics[0].requirement_ids == [1, 2]
    assert not ctx.exam_vars

# ---------- S-a: proper + proper pairs prefer a free day between them ----------


def test_sa_proper_pair_not_on_adjacent_days():
    data = make_input([D1, D2, D3], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    ctx, _, result = solve(data)

    # 2 weighted S-a penalties + 1 S-b max_load + 1 S-e day balance.
    assert len(ctx.objective_terms) == 4
    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 2


def test_sa_adjacent_days_allowed_when_dates_are_short():
    data = make_input([D1, D2], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 1


def test_sa_sunday_counts_as_the_free_day():
    data = make_input([SATURDAY, MONDAY], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 2
    assert max(session_loads(ctx, result).values()) == 100


def test_sa_no_penalty_for_no_time_overlap_pairs():
    data = make_input([D1, D2, D3], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")])
    ctx, _, _ = solve(data)

    # Only the S-d same-day penalty, the S-b max_load and the S-e day balance, no S-a penalties.
    assert len(ctx.objective_terms) == 3


# ---------- S-b: balance the number of students per session ----------


def session_loads(ctx, result) -> dict[int, int]:
    """Students per session in the solution (sessions without exams are left out)."""
    loads: dict[int, int] = {}
    for exam_vars in ctx.exam_vars.values():
        for part in exam_vars.parts.values():
            for start, chosen in part.starts.items():
                if result.solver.value(chosen):
                    session = ctx.session_of[start]
                    loads[session] = loads.get(session, 0) + part.student_count
    return loads


def test_sb_four_exams_on_one_day_are_split_two_per_session():
    data = make_input([D1], [exam(rid) for rid in (1, 2, 3, 4)])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert session_loads(ctx, result) == {0: 200, 1: 200}


def test_sb_split_exam_loads_both_sessions_of_its_day():
    data = make_input(
        [D1, D2],
        [exam(1, students=546, venue_type="DRAWING_OFFICE"), exam(2)],
        venues=DRAWING + [HALL],
    )
    ctx, _, result = solve(data)
    loads = session_loads(ctx, result)

    assert result.status == SolveStatus.OPTIMAL
    morning = ctx.session_of[start_of(ctx, result, 1, part=1)]
    evening = ctx.session_of[start_of(ctx, result, 1, part=2)]
    # Exam 2 goes to the other day, so the split exam's sessions hold only its own parts.
    assert loads[morning] == 290
    assert loads[evening] == 256
    assert max(loads.values()) == 290


def test_sb_never_beats_sa():
    # Sessions: D1 evening, D2 morning, D3 evening (the other D1/D3 slots are removed).
    # H1 and H2 (500 students, 240 min) only fit evening sessions, and NO_TIME_OVERLAP keeps them
    # apart, so they fill D1 evening and D3 evening.
    # The proper pair A (exam 1, 500) and B (exam 2, 100) keeps its free day only on D1 + D3, where
    # A shares a session with H1 or H2: busiest session 1000.
    # On adjacent days A could sit alone on D2 morning: busiest session 600. S-a must still win.
    data = make_input(
        [D1, D2, D3],
        [exam(1, students=500), exam(2), exam(3, minutes=240, students=500), exam(4, minutes=240, students=500)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY"), conflict(3, 4, "NO_TIME_OVERLAP")],
        morning_only=[D2],
    )
    raw = data.model_dump(by_alias=True, mode="json")
    raw["timeslots"] = [
        slot for slot in raw["timeslots"] if slot["date"] == D2 or slot["startTime"] >= "13:30"
    ]
    ctx, _, result = solve(SolverInput.model_validate(raw))

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 2
    assert max(session_loads(ctx, result).values()) == 1000


def test_sb_balances_sessions_when_sa_has_no_choice():
    data = make_input(
        [D1, D2],
        [exam(1), exam(2), exam(3), exam(4)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY")],
    )
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 1
    assert session_loads(ctx, result) == {0: 100, 1: 100, 2: 100, 3: 100}


# ---------- S-c: big exams prefer the morning session ----------


def test_sc_big_exam_starts_in_the_morning():
    ctx, _, result = solve(make_input([D1], [exam(1, students=500)]))

    # S-b max_load + one S-c term for the evening start.
    assert len(ctx.objective_terms) == 2
    assert result.status == SolveStatus.OPTIMAL
    assert start_time(ctx, result, 1) == "09:00"


def test_sc_no_term_for_499_students():
    ctx, _, _ = solve(make_input([D1], [exam(1, students=499)]))

    # Only the S-b max_load term.
    assert len(ctx.objective_terms) == 1


def test_sc_no_term_for_split_exam():
    data = make_input([D1], [exam(1, students=546, venue_type="DRAWING_OFFICE")], venues=DRAWING)
    ctx, _, _ = solve(data)

    assert ctx.exam_vars[1].is_split
    assert len(ctx.objective_terms) == 1


# ---------- S-d: repeat-student pairs prefer different days ----------


def test_sd_repeat_pair_on_different_days():
    data = make_input([D1, D2], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert day_of(ctx, result, 1) != day_of(ctx, result, 2)


def test_sd_same_day_allowed_with_one_day():
    data = make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert day_of(ctx, result, 1) == day_of(ctx, result, 2)
    assert session_of(ctx, result, 1) != session_of(ctx, result, 2)


# ---------- Priority between soft rules ----------


def test_priority_sa_over_sd():
    # D2 has no evening, so exam 3 (240 min) can only be on D1 or D3.
    # The proper pair 1 + 2 keeps its free day only on D1 + D3; exam 3 then shares a day with one of them.
    # Exam 3 is a repeat pair with both, so S-d alone would put 1 + 2 on D2 + D1/D3 (adjacent) and give
    # exam 3 the last free day. S-a must win: 1 + 2 stay two days apart.
    data = make_input(
        [D1, D2, D3],
        [exam(1), exam(2), exam(3, minutes=240)],
        conflicts=[
            conflict(1, 2, "DIFFERENT_DAY"),
            conflict(1, 3, "NO_TIME_OVERLAP"),
            conflict(2, 3, "NO_TIME_OVERLAP"),
        ],
        morning_only=[D2],
    )
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 2
    assert day_of(ctx, result, 3) in (day_of(ctx, result, 1), day_of(ctx, result, 2))


def test_priority_sd_over_sb():
    # Sessions: D1 morning, D2 morning, D2 evening.
    # Exam 3 (240 min) only fits D2 evening; the DIFFERENT_DAY pair 3 + 4 forces exam 4 (500) onto D1 morning.
    # With 2 days that pair is always adjacent, so its S-a penalty is the same in every solution.
    # The repeat pair 1 + 2 (100 each): on the same day (D2 morning + evening) the busiest session is 500;
    # on different days one of them joins exam 4 on D1 morning: 600. S-d must win: different days.
    data = make_input(
        [D1, D2],
        [exam(1), exam(2), exam(3, minutes=240), exam(4, students=500)],
        conflicts=[conflict(1, 2, "NO_TIME_OVERLAP"), conflict(3, 4, "DIFFERENT_DAY")],
        morning_only=[D1],
    )
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert day_of(ctx, result, 4) == 0
    assert day_of(ctx, result, 1) != day_of(ctx, result, 2)
    assert max(session_loads(ctx, result).values()) == 600


def test_priority_sb_over_sc():
    # One day. The split drawing exam puts 290 students in the morning and 256 in the evening.
    # The big exam 2 (500) prefers the morning (S-c), but that makes the morning 790 instead of the
    # evening 756. S-b must win: exam 2 goes to the evening.
    data = make_input(
        [D1],
        [exam(1, students=546, venue_type="DRAWING_OFFICE"), exam(2, students=500)],
        venues=DRAWING + [HALL],
    )
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert start_time(ctx, result, 2) == "13:30"
    assert max(session_loads(ctx, result).values()) == 756


# ---------- S-e: balance the number of students per day ----------


def day_loads(ctx, result) -> dict[int, int]:
    """Students per calendar day in the solution (days without exams are left out)."""
    loads: dict[int, int] = {}
    for exam_vars in ctx.exam_vars.values():
        for part in exam_vars.parts.values():
            for start, chosen in part.starts.items():
                if result.solver.value(chosen):
                    day = ctx.day_index[start]
                    loads[day] = loads.get(day, 0) + part.student_count
    return loads


def test_se_two_equal_exams_go_on_different_days():
    ctx, _, result = solve(make_input([D1, D2], [exam(1), exam(2)]))

    assert result.status == SolveStatus.OPTIMAL
    assert day_of(ctx, result, 1) != day_of(ctx, result, 2)


def test_se_four_equal_exams_two_per_day():
    ctx, _, result = solve(make_input([D1, D2], [exam(rid) for rid in (1, 2, 3, 4)]))

    assert result.status == SolveStatus.OPTIMAL
    assert day_loads(ctx, result) == {0: 200, 1: 200}


def test_se_one_date_adds_no_term():
    ctx, _, result = solve(make_input([D1], [exam(1), exam(2)]))

    # Only the S-b max_load term.
    assert len(ctx.objective_terms) == 1
    assert result.status == SolveStatus.OPTIMAL


def test_priority_sb_over_se():
    # D1 has two sessions, D2 only a morning: 3 sessions for 6 exams of 100 students.
    # Without S-e the busiest session is at best 200 (two exams per session), which puts 400 on D1
    # and 200 on D2. Even days (300 + 300) would need 3 exams in D2's only session: 300.
    # S-b must win: busiest session 200, days 400 / 200.
    data = make_input([D1, D2], [exam(rid) for rid in range(1, 7)], morning_only=[D2])
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert max(session_loads(ctx, result).values()) == 200
    assert day_loads(ctx, result) == {0: 400, 1: 200}


def test_priority_sa_over_se():
    # D2 has no evening, so exam 3 (240 min) can only be on D1 or D3 (evening).
    # The proper pair 1 + 2 keeps its free day only on D1 + D3, which leaves D2 empty: day loads
    # 200 / 0 / 100. On adjacent days (one of them on D2) every day would get 100.
    # S-a must win: 1 + 2 stay two days apart.
    data = make_input(
        [D1, D2, D3],
        [exam(1), exam(2), exam(3, minutes=240)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY")],
        morning_only=[D2],
    )
    ctx, _, result = solve(data)

    assert result.status == SolveStatus.OPTIMAL
    assert abs(day_of(ctx, result, 1) - day_of(ctx, result, 2)) == 2
    assert 1 not in day_loads(ctx, result)


def test_soft_weights_follow_the_formulas():
    # total = 800 students, big = 1 (exam 1 has 600), repeat_pairs = 1 (2 + 3).
    data = make_input(
        [D1, D2],
        [exam(1, students=600), exam(2), exam(3)],
        conflicts=[conflict(1, 2, "DIFFERENT_DAY"), conflict(2, 3, "NO_TIME_OVERLAP")],
    )
    ctx = build_context(data)
    ctx.diagnostics += precheck_exams(ctx)
    add_exam_variables(ctx)

    c = 1
    e = 1 + 1
    b = e * (800 + 1)
    d = b * (800 + 1)
    a = d * (1 + 1)
    assert _soft_weights(ctx) == SoftWeights(a=a, d=d, b=b, e=e, c=c)
    assert (a, d, b, e, c) == (2_566_404, 1_283_202, 1_602, 2, 1)
