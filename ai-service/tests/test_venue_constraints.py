"""Tests for the venue rules, solved together with the real exam variables."""

from app.schemas import SolverInput
from app.schemas.solver_output import DiagnosticCode, DiagnosticSource, SolveStatus
from app.solver.exam_constraints import add_exam_constraints, add_exam_variables, precheck_exams
from app.solver.model import build_context, run
from app.solver.venue_constraints import add_venue_constraints, extract_venue_allocations, precheck_venues

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
DATE = "2026-12-01"

# Slot ids: morning 09:00-12:30 is 1..7 (10:00 = 3, 10:30 = 4); evening 13:30-18:00 is 8..16.
MORNING = list(range(1, 8))


def slot_times(first: str, count: int) -> list[tuple[str, str]]:
    hour, minute = map(int, first.split(":"))
    start = hour * 60 + minute
    times = []
    for i in range(count):
        begin, end = start + 30 * i, start + 30 * (i + 1)
        times.append((f"{begin // 60:02d}:{begin % 60:02d}", f"{end // 60:02d}:{end % 60:02d}"))
    return times


def make_input(exams, venues, evening=False, fixed_assignments=None) -> SolverInput:
    """One day with a morning session (and an evening session when asked)."""
    sessions = [("09:00", 7), ("13:30", 9)] if evening else [("09:00", 7)]
    slots = []
    for first, count in sessions:
        for start, end in slot_times(first, count):
            slots.append({"timeslotId": len(slots) + 1, "date": DATE, "startTime": start, "endTime": end})
    if fixed_assignments is None:
        # The schema requires a fixed assignment for every exam with a requiredVenueType.
        fixed_assignments = [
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
        "timeslots": slots,
        "venues": venues,
        "fixedAssignments": fixed_assignments,
    })


def exam(rid, groups, duration=60, venue_type=None):
    return {
        "requirementId": rid,
        "moduleId": rid,
        "moduleCode": f"M{rid}",
        "moduleName": f"Module {rid}",
        "curriculum": "C-23",
        "durationMinutes": duration,
        "requiredVenueType": venue_type,
        "studentCount": sum(groups.values()),
        "groups": [{"groupId": gid, "studentCount": count} for gid, count in groups.items()],
    }


def venue(vid, capacity, venue_type="LECTURE_HALL", unavailable=(), priority=1):
    return {
        "venueId": vid,
        "venueName": f"V{vid}",
        "venueType": venue_type,
        "examCapacity": capacity,
        "priority": priority,
        "unavailableTimeslotIds": list(unavailable),
    }


def prepare(data: SolverInput):
    """Context with exam variables, after the exam precheck (as in build_model)."""
    ctx = build_context(data)
    ctx.diagnostics += precheck_exams(ctx)
    add_exam_variables(ctx)
    return ctx


def solve(data: SolverInput):
    # Venue problems are recorded so add_venue_constraints skips them; unlike build_model, the exam
    # keeps its exam variables, so the venue tests can still check precheck_venues on it.
    ctx = prepare(data)
    ctx.diagnostics += precheck_venues(ctx)
    add_exam_constraints(ctx)
    add_venue_constraints(ctx)
    return ctx, run(ctx, 10)


def allocations(ctx, result, part=1):
    return {
        rid: extract_venue_allocations(ctx, result.solver, rid, part)
        for rid in ctx.venue_vars.allowed_venues
    }


def venue_ids(ctx, result, rid, part=1) -> list[int]:
    return [v.venue_id for v in extract_venue_allocations(ctx, result.solver, rid, part)]


def start_time(ctx, result, rid, part=1) -> str:
    starts = ctx.exam_vars[rid].parts[part].starts
    start = next(slot_id for slot_id, var in starts.items() if result.solver.value(var))
    return f"{ctx.slot_by_id[start].start_time:%H:%M}"


# ---------- Group splitting ----------


def test_large_group_is_split_over_several_halls():
    data = make_input(
        [exam(1, {10: 599})],
        [venue(1, 145), venue(2, 145), venue(3, 140), venue(4, 80), venue(5, 36), venue(6, 53)],
    )
    ctx, result = solve(data)
    assert result.status in SOLVED
    venues = allocations(ctx, result)[1]
    assert sum(v.allocated_count for v in venues) == 599
    assert len(venues) == 6  # 599 needs every hall (total capacity 599)
    for v in venues:
        assert sum(g.allocated_count for g in v.groups) == v.allocated_count


def test_each_group_is_fully_seated():
    data = make_input([exam(1, {10: 120, 11: 90})], [venue(1, 100), venue(2, 100), venue(3, 100)])
    ctx, result = solve(data)
    assert result.status in SOLVED
    per_group = {}
    for v in allocations(ctx, result)[1]:
        for g in v.groups:
            per_group[g.group_id] = per_group.get(g.group_id, 0) + g.allocated_count
    assert per_group == {10: 120, 11: 90}


# ---------- Capacity ----------


def test_not_enough_capacity_is_reported_and_skipped():
    data = make_input([exam(1, {10: 201})], [venue(1, 100), venue(2, 100)])
    ctx, _ = solve(data)
    assert [d.code for d in precheck_venues(ctx)] == [DiagnosticCode.CAPACITY_TOO_SMALL]
    assert 1 not in ctx.venue_vars.allowed_venues


def test_allocation_never_exceeds_capacity():
    data = make_input([exam(1, {10: 250})], [venue(1, 100), venue(2, 100), venue(3, 100)])
    ctx, result = solve(data)
    assert result.status in SOLVED
    for v in allocations(ctx, result)[1]:
        assert v.allocated_count <= 100


# ---------- Venue sharing (several exams in the same venue and session) ----------


def test_two_exams_share_a_hall_when_they_fit_together():
    # Old timetable: NCC held EC7205 (29) + EE7204 (13) + IS5123 (86) together.
    data = make_input([exam(1, {10: 29}), exam(2, {20: 13}), exam(3, {30: 86})], [venue(1, 140)])
    ctx, result = solve(data)
    assert result.status in SOLVED
    for rid in (1, 2, 3):
        assert venue_ids(ctx, result, rid) == [1]


def test_shared_hall_capacity_counts_all_exams():
    data = make_input([exam(1, {10: 80}), exam(2, {20: 80})], [venue(1, 140)])
    _, result = solve(data)
    assert result.status == SolveStatus.INFEASIBLE


def test_exams_of_different_length_in_one_session_share_capacity():
    # Both start at 09:00 (H2), so the 60- and 120-minute exams overlap in the first hour.
    data = make_input([exam(1, {10: 80}, duration=60), exam(2, {20: 80}, duration=120)], [venue(1, 140)])
    _, result = solve(data)
    assert result.status == SolveStatus.INFEASIBLE


def test_morning_and_evening_exams_can_each_use_the_full_hall():
    data = make_input([exam(1, {10: 140}), exam(2, {20: 140})], [venue(1, 140)], evening=True)
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert {start_time(ctx, result, 1), start_time(ctx, result, 2)} == {"09:00", "13:30"}


# ---------- Availability ----------


def test_unavailable_slot_blocks_the_venue():
    # Slot 3 (10:00) is unavailable; a 90-minute exam from 09:00 covers 09:00, 09:30 and 10:00.
    data = make_input([exam(1, {10: 50}, duration=90)], [venue(1, 100, unavailable=[3])])
    _, result = solve(data)
    assert result.status == SolveStatus.INFEASIBLE


def test_unavailable_venue_is_avoided():
    data = make_input([exam(1, {10: 50}, duration=90)], [venue(1, 100, unavailable=[3]), venue(2, 100)])
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 1) == [2]


def test_solver_moves_exam_away_from_unavailable_session():
    data = make_input([exam(1, {10: 50})], [venue(1, 100, unavailable=MORNING)], evening=True)
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert start_time(ctx, result, 1) == "13:30"


def test_one_unavailable_middle_slot_blocks_the_hall_for_a_long_exam():
    # Slot 4 (10:30) is unavailable in V1; a 180-minute exam from 09:00 covers it.
    data = make_input([exam(1, {10: 50}, duration=180)], [venue(1, 100, unavailable=[4]), venue(2, 100)])
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 1) == [2]


def test_one_unavailable_middle_slot_moves_a_two_hall_exam_to_the_evening():
    # 150 students need both halls; V1 is blocked at 10:30, so the morning is impossible.
    data = make_input(
        [exam(1, {10: 150}, duration=180)], [venue(1, 100, unavailable=[4]), venue(2, 100)], evening=True
    )
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert start_time(ctx, result, 1) == "13:30"
    assert venue_ids(ctx, result, 1) == [1, 2]


# ---------- Venue type ----------


def test_computer_center_exam_only_uses_computer_centers():
    data = make_input(
        [exam(1, {10: 60}, venue_type="COMPUTER_CENTER")],
        [venue(1, 300, "LECTURE_HALL"), venue(2, 60, "COMPUTER_CENTER")],
    )
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 1) == [2]


def test_drawing_office_exam_does_not_fall_back_to_a_hall():
    # The only drawing office is unavailable all morning; the free lecture hall must not be used.
    data = make_input(
        [exam(1, {10: 60}, venue_type="DRAWING_OFFICE")],
        [venue(1, 300, "LECTURE_HALL"), venue(2, 100, "DRAWING_OFFICE", unavailable=MORNING)],
    )
    _, result = solve(data)
    assert result.status == SolveStatus.INFEASIBLE


def test_untyped_exam_does_not_use_computer_center_or_drawing_office():
    data = make_input(
        [exam(1, {10: 60})],
        [venue(1, 500, "COMPUTER_CENTER"), venue(2, 500, "DRAWING_OFFICE"), venue(3, 60, "LECTURE_HALL")],
    )
    ctx, result = solve(data)
    assert ctx.venue_vars.allowed_venues[1] == [3]
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 1) == [3]


# ---------- Fixed assignments ----------


def test_fixed_venue_ids_are_respected():
    data = make_input(
        [exam(1, {10: 50}, venue_type="LECTURE_HALL")],
        [venue(1, 100), venue(2, 100)],
        fixed_assignments=[{"requirementId": 1, "venueIds": [2]}],
    )
    ctx, result = solve(data)
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 1) == [2]


# ---------- Split drawing exams (H4) ----------


def test_split_drawing_exam_fills_drawing_offices_in_both_parts():
    data = make_input(
        [exam(1, {10: 300, 11: 246}, duration=180, venue_type="DRAWING_OFFICE")],
        [venue(1, 145, "DRAWING_OFFICE"), venue(2, 145, "DRAWING_OFFICE"), venue(3, 600, "LECTURE_HALL")],
        evening=True,
    )
    ctx, result = solve(data)
    assert ctx.exam_vars[1].is_split
    assert result.status in SOLVED

    morning = extract_venue_allocations(ctx, result.solver, 1, part=1)
    evening = extract_venue_allocations(ctx, result.solver, 1, part=2)
    assert {v.venue_id: v.allocated_count for v in morning} == {1: 145, 2: 145}
    assert sum(v.allocated_count for v in evening) == 256
    assert {v.venue_id for v in evening} <= {1, 2}

    per_group = {}
    for v in morning + evening:
        assert sum(g.allocated_count for g in v.groups) == v.allocated_count
        for g in v.groups:
            per_group[g.group_id] = per_group.get(g.group_id, 0) + g.allocated_count
    assert per_group == {10: 300, 11: 246}


# ---------- Precheck ----------


def test_exam_skipped_by_exam_precheck_does_not_crash():
    # 300 minutes is longer than every session, so the exam has no variables.
    data = make_input([exam(1, {10: 50}, duration=300), exam(2, {20: 50})], [venue(1, 100)], evening=True)
    ctx, result = solve(data)
    assert 1 not in ctx.exam_vars
    assert 1 not in ctx.venue_vars.allowed_venues
    assert result.status in SOLVED
    assert venue_ids(ctx, result, 2) == [1]


def test_precheck_no_venue_of_type():
    data = make_input([exam(1, {10: 60})], [venue(1, 500, "COMPUTER_CENTER")])
    ctx = prepare(data)
    diagnostics = precheck_venues(ctx)

    assert [d.code for d in diagnostics] == [DiagnosticCode.NO_VENUE_OF_TYPE]
    assert diagnostics[0].source == DiagnosticSource.SOLVER
    assert diagnostics[0].requirement_ids == [1]


def test_precheck_capacity_too_small():
    data = make_input([exam(1, {10: 201})], [venue(1, 100), venue(2, 100)])
    ctx = prepare(data)
    diagnostics = precheck_venues(ctx)

    assert [d.code for d in diagnostics] == [DiagnosticCode.CAPACITY_TOO_SMALL]
    assert diagnostics[0].requirement_ids == [1]
    assert diagnostics[0].details == {"students": 201, "capacity": 200}
