"""Tests for Phase 1 of the solver: solve() from input to a valid SolverOutput."""

import importlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.schemas import SolverInput, SolverOutput
from app.schemas.solver_output import DiagnosticCode, SolveStatus
from app.solver import solve
from app.solver.model import RunResult

# app.solver.solve is the function; the module is needed for monkeypatching run().
solve_module = importlib.import_module("app.solver.solve")
unscheduled_limit = solve_module.unscheduled_limit

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
FIXTURES = Path(__file__).parent / "fixtures"
D1, D2 = "2026-12-01", "2026-12-02"


# ---------- Helpers ----------


def slot_times(first: str, count: int) -> list[tuple[str, str]]:
    hour, minute = map(int, first.split(":"))
    start = hour * 60 + minute
    times = []
    for i in range(count):
        begin, end = start + 30 * i, start + 30 * (i + 1)
        times.append((f"{begin // 60:02d}:{begin % 60:02d}", f"{end // 60:02d}:{end % 60:02d}"))
    return times


def exam(rid, students=50, duration=180, venue_type=None, groups=None) -> dict:
    groups = groups or {rid * 10: students}
    return {
        "requirementId": rid,
        "moduleId": rid,
        "moduleCode": f"M{rid}",
        "moduleName": f"Module {rid}",
        "curriculum": "C-23",
        "durationMinutes": duration,
        "requiredVenueType": venue_type,
        "studentCount": students,
        "groups": [{"groupId": gid, "studentCount": count} for gid, count in groups.items()],
    }


def venue(vid, capacity, venue_type="LECTURE_HALL") -> dict:
    return {
        "venueId": vid,
        "venueName": f"V{vid}",
        "venueType": venue_type,
        "examCapacity": capacity,
        "priority": 1,
        "unavailableTimeslotIds": [],
    }


def conflict(first, second, conflict_type) -> dict:
    return {
        "firstRequirementId": first,
        "secondRequirementId": second,
        "conflictType": conflict_type,
        "firstHasProperStudents": True,
        "secondHasProperStudents": True,
    }


HALL = venue(1, 5000)


def make_input(dates, exams, venues=(HALL,), conflicts=()) -> SolverInput:
    """Morning 09:00-12:30 and evening 13:30-18:00 on each date."""
    slots = []
    for day in dates:
        for first, count in (("09:00", 7), ("13:30", 9)):
            for start, end in slot_times(first, count):
                slots.append({"timeslotId": len(slots) + 1, "date": day, "startTime": start, "endTime": end})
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
        "timeslots": slots,
        "venues": list(venues),
        "conflictPairs": list(conflicts),
        "fixedAssignments": fixed,
    })


def small_input() -> SolverInput:
    return SolverInput.model_validate(json.loads((FIXTURES / "small_input.json").read_text(encoding="utf-8")))


def codes(output: SolverOutput) -> list[DiagnosticCode]:
    return [d.code for d in output.diagnostics]


def by_id(output: SolverOutput) -> dict:
    return {a.requirement_id: a for a in output.assignments}


# ---------- Solved ----------


def test_small_input_solves():
    output = solve(small_input(), 10)

    assert output.status in SOLVED
    assert output.unscheduled == []
    assert output.diagnostics == []
    assert sorted(a.requirement_id for a in output.assignments) == [101, 102, 103, 104, 105]
    SolverOutput.model_validate(output.model_dump(by_alias=True))


def test_times_and_slots_match():
    data = small_input()
    output = solve(data, 10)
    minutes = {e.requirement_id: e.duration_minutes for e in data.exams}

    for a in output.assignments:
        end = datetime.combine(a.date, a.start_time) + timedelta(minutes=minutes[a.requirement_id])
        assert a.end_time == end.time()
        assert a.timeslot_ids[0] == a.start_timeslot_id


def test_165_minute_exam_ends_inside_its_last_slot():
    output = solve(make_input([D1], [exam(1, duration=165)]), 10)

    assignment = output.assignments[0]
    assert len(assignment.timeslot_ids) == 6
    end = datetime.combine(assignment.date, assignment.start_time) + timedelta(minutes=165)
    assert assignment.end_time == end.time()


def test_venue_totals_equal_student_count():
    output = solve(small_input(), 10)

    for a in output.assignments:
        assert sum(v.allocated_count for v in a.venues) == a.student_count


def test_different_day_pair_on_different_dates():
    output = solve(make_input([D1, D2], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")]), 10)
    assignments = by_id(output)

    assert output.status in SOLVED
    assert assignments[1].date != assignments[2].date


def test_no_time_overlap_pair_shares_no_slots():
    output = solve(make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "NO_TIME_OVERLAP")]), 10)
    assignments = by_id(output)

    assert output.status in SOLVED
    assert not set(assignments[1].timeslot_ids) & set(assignments[2].timeslot_ids)


def test_split_drawing_exam_gives_two_parts():
    data = make_input(
        [D1],
        [exam(1, students=546, venue_type="DRAWING_OFFICE", groups={10: 300, 11: 246})],
        venues=[venue(1, 145, "DRAWING_OFFICE"), venue(2, 145, "DRAWING_OFFICE")],
    )
    output = solve(data, 10)

    assert output.status in SOLVED
    part1, part2 = output.assignments
    assert (part1.requirement_id, part1.part, part1.student_count) == (1, 1, 290)
    assert (part2.requirement_id, part2.part, part2.student_count) == (1, 2, 256)
    assert part1.date == part2.date
    assert part1.end_time <= part2.start_time


# ---------- Precheck failures ----------


def test_one_precheck_failure_is_unscheduled():
    # 20 exams -> limit 1. Exam 1 (300 min) is longer than every session.
    exams = [exam(1, duration=300)] + [exam(rid) for rid in range(2, 21)]
    output = solve(make_input([D1, D2], exams), 10)

    assert output.status in SOLVED
    assert [u.requirement_id for u in output.unscheduled] == [1]
    precheck = next(d for d in output.diagnostics if d.code == DiagnosticCode.EXAM_LONGER_THAN_SESSION)
    assert output.unscheduled[0].message == precheck.message
    partial = next(d for d in output.diagnostics if d.code == DiagnosticCode.PARTIAL_SCHEDULE)
    assert partial.requirement_ids == [1]
    assert partial.details == {"scheduledExams": 19, "unscheduledExams": 1, "limit": 1}
    assert sorted(a.requirement_id for a in output.assignments) == list(range(2, 21))
    SolverOutput.model_validate(output.model_dump(by_alias=True))


def test_too_many_precheck_failures_is_infeasible_without_solving(monkeypatch):
    def fail_if_called(*_):
        raise AssertionError("the solver must not run")

    monkeypatch.setattr(solve_module, "run", fail_if_called)
    # 20 exams -> limit 1, but 2 exams are too long.
    exams = [exam(1, duration=300), exam(2, duration=300)] + [exam(rid) for rid in range(3, 21)]
    output = solve(make_input([D1, D2], exams), 10)

    assert output.status == SolveStatus.INFEASIBLE
    assert output.assignments == []
    assert output.unscheduled == []
    assert codes(output).count(DiagnosticCode.EXAM_LONGER_THAN_SESSION) == 2
    summary = next(d for d in output.diagnostics if d.code == DiagnosticCode.NO_SOLUTION_FOUND)
    assert summary.details == {"failedExams": 2, "limit": 1, "examCount": 20}
    assert output.stats.solve_time_seconds == 0.0


def test_every_exam_fails_the_precheck():
    output = solve(make_input([D1], [exam(1, duration=300)]), 10)

    assert output.status == SolveStatus.INFEASIBLE
    assert output.assignments == []
    assert codes(output) == [DiagnosticCode.EXAM_LONGER_THAN_SESSION]


# ---------- Not solved ----------


def test_impossible_input_is_infeasible():
    output = solve(make_input([D1], [exam(1), exam(2)], conflicts=[conflict(1, 2, "DIFFERENT_DAY")]), 10)

    assert output.status == SolveStatus.INFEASIBLE
    assert output.assignments == []
    reason = next(d for d in output.diagnostics if d.code == DiagnosticCode.NO_SOLUTION_FOUND)
    assert reason.details == {"examCount": 2, "availableDays": 1}


@pytest.mark.parametrize(
    "status, code",
    [
        (SolveStatus.UNKNOWN, DiagnosticCode.TIME_LIMIT_REACHED),
        (SolveStatus.MODEL_INVALID, DiagnosticCode.INTERNAL_ERROR),
    ],
)
def test_unsolved_status_has_its_diagnostic(monkeypatch, status, code):
    # A real UNKNOWN depends on machine speed, so run() is replaced to make the test reliable.
    def fake_run(ctx, time_limit_seconds):
        return RunResult(solver=None, status=status, solve_time_seconds=0.5,
                         objective_value=None, best_bound=None)

    monkeypatch.setattr(solve_module, "run", fake_run)
    output = solve(make_input([D1], [exam(1)]), 0.5)

    assert output.status == status
    assert output.assignments == []
    assert codes(output) == [code]
    assert output.stats.solve_time_seconds == 0.5


# ---------- V-4: fixed venues are reserved on their exam's day ----------


DO1 = venue(1, 145, "DRAWING_OFFICE")
DO2 = venue(2, 145, "DRAWING_OFFICE")
NCC = venue(3, 140, "COMPUTER_CENTER")
DRAWING_OFFICES = {1, 2}


def venues_of(output: SolverOutput, rid: int) -> set[int]:
    """Venue ids used by every part of the exam."""
    return {v.venue_id for a in output.assignments if a.requirement_id == rid for v in a.venues}


def assert_valid(output: SolverOutput) -> None:
    SolverOutput.model_validate(output.model_dump(by_alias=True))


def test_untyped_exam_uses_drawing_office_on_another_day():
    # Exam 2 (400) needs more than NCC + LT (220), so it must use a drawing office: on another day.
    lt = venue(4, 80, "LECTURE_THEATRE")
    data = make_input([D1, D2], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 400)],
                      venues=[DO1, DO2, NCC, lt])
    output = solve(data, 10)
    assignments = by_id(output)

    assert output.status in SOLVED
    assert assignments[1].date != assignments[2].date
    assert venues_of(output, 2) & DRAWING_OFFICES
    assert_valid(output)


def test_drawing_exam_uses_one_office_and_frees_the_other():
    # Exam 2 (250) needs one drawing office + NCC (285), so the drawing exam (100) must use only one.
    data = make_input([D1], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 250)], venues=[DO1, DO2, NCC])
    output = solve(data, 10)

    assert output.status in SOLVED
    drawing = venues_of(output, 1)
    assert len(drawing) == 1
    assert venues_of(output, 2) & DRAWING_OFFICES == DRAWING_OFFICES - drawing
    assert_valid(output)


def test_untyped_exam_too_big_without_drawing_offices_is_infeasible():
    # The drawing exam keeps at least one office for the day: 145 + 140 = 285 seats < 300.
    data = make_input([D1], [exam(1, 100, venue_type="DRAWING_OFFICE"), exam(2, 300)], venues=[DO1, DO2, NCC])
    output = solve(data, 10)

    assert output.status == SolveStatus.INFEASIBLE


def test_split_drawing_exam_keeps_both_offices_for_its_day():
    data = make_input(
        [D1],
        [exam(1, 400, venue_type="DRAWING_OFFICE", groups={10: 200, 11: 200}), exam(2, 100)],
        venues=[DO1, DO2, NCC],
    )
    output = solve(data, 10)

    assert output.status in SOLVED
    assert sorted(a.part for a in output.assignments if a.requirement_id == 1) == [1, 2]
    assert venues_of(output, 2) == {3}
    assert_valid(output)


def test_untyped_exam_avoids_reserved_office_in_both_sessions():
    # The drawing exam (250) needs both offices; exam 2 may not use them in either session of the day.
    data = make_input([D1], [exam(1, 250, venue_type="DRAWING_OFFICE"), exam(2, 60)], venues=[DO1, DO2, NCC])
    output = solve(data, 10)

    assert output.status in SOLVED
    assert venues_of(output, 1) == DRAWING_OFFICES
    assert not venues_of(output, 2) & DRAWING_OFFICES
    assert_valid(output)


# ---------- Limit ----------


def test_unscheduled_limit():
    assert unscheduled_limit(150) == 8
    assert unscheduled_limit(20) == 1
