"""Tests for build_model: prechecks, removed exams, objective and a full solve."""

import json
from pathlib import Path

from app.schemas import SolverInput
from app.schemas.solver_output import DiagnosticCode, SolveStatus
from app.solver import build_model, run

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
FIXTURES = Path(__file__).parent / "fixtures"
DATE = "2026-12-01"


def slot_times(first: str, count: int) -> list[tuple[str, str]]:
    hour, minute = map(int, first.split(":"))
    start = hour * 60 + minute
    times = []
    for i in range(count):
        begin, end = start + 30 * i, start + 30 * (i + 1)
        times.append((f"{begin // 60:02d}:{begin % 60:02d}", f"{end // 60:02d}:{end % 60:02d}"))
    return times


def make_input(exams, venues, conflicts=()) -> SolverInput:
    """One day: morning 09:00-12:30 and evening 13:30-18:00."""
    slots = []
    for first, count in (("09:00", 7), ("13:30", 9)):
        for start, end in slot_times(first, count):
            slots.append({"timeslotId": len(slots) + 1, "date": DATE, "startTime": start, "endTime": end})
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
        "venues": venues,
        "conflictPairs": list(conflicts),
        "fixedAssignments": fixed,
    })


def exam(rid, students, duration=180, venue_type=None, groups=None):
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


def venue(vid, capacity, venue_type="LECTURE_HALL"):
    return {
        "venueId": vid,
        "venueName": f"V{vid}",
        "venueType": venue_type,
        "examCapacity": capacity,
        "priority": 1,
        "unavailableTimeslotIds": [],
    }


def different_day(first, second) -> dict:
    return {
        "firstRequirementId": first,
        "secondRequirementId": second,
        "conflictType": "DIFFERENT_DAY",
        "firstHasProperStudents": True,
        "secondHasProperStudents": True,
    }


def small_input() -> SolverInput:
    return SolverInput.model_validate(json.loads((FIXTURES / "small_input.json").read_text(encoding="utf-8")))


def test_small_input_solves():
    ctx = build_model(small_input())
    result = run(ctx, 10)

    assert ctx.diagnostics == []
    assert len(ctx.exam_vars) == 5
    assert result.status in SOLVED


def test_objective_is_set_when_there_are_soft_terms():
    ctx = build_model(small_input())

    assert ctx.objective_terms
    assert ctx.model.has_objective()


def test_exam_precheck_runs_once():
    # 300 minutes is longer than every session.
    ctx = build_model(make_input([exam(1, 50, duration=300), exam(2, 50)], [venue(1, 100)]))

    assert [d.code for d in ctx.diagnostics] == [DiagnosticCode.EXAM_LONGER_THAN_SESSION]
    assert ctx.diagnostics[0].requirement_ids == [1]
    assert 1 not in ctx.exam_vars
    assert run(ctx, 10).status in SOLVED


def test_exam_with_too_few_seats_is_removed_and_frees_its_pair():
    # Exam 1 needs 201 seats but the halls seat 200. With one day, its DIFFERENT_DAY pair with
    # exam 2 would make the model infeasible if exam 1 were still scheduled.
    data = make_input([exam(1, 201), exam(2, 50)], [venue(1, 100), venue(2, 100)], [different_day(1, 2)])
    ctx = build_model(data)
    result = run(ctx, 10)

    assert [d.code for d in ctx.diagnostics] == [DiagnosticCode.CAPACITY_TOO_SMALL]
    assert 1 not in ctx.exam_vars
    assert 1 not in ctx.venue_vars.allowed_venues
    assert 2 in ctx.exam_vars
    assert result.status in SOLVED


def test_exam_without_venue_of_type_is_removed_and_frees_its_pair():
    # Exam 1 has no type, and the only venue is a computer center, which untyped exams may not use.
    data = make_input(
        [exam(1, 50), exam(2, 50, venue_type="COMPUTER_CENTER")],
        [venue(1, 100, "COMPUTER_CENTER")],
        [different_day(1, 2)],
    )
    ctx = build_model(data)
    result = run(ctx, 10)

    assert [d.code for d in ctx.diagnostics] == [DiagnosticCode.NO_VENUE_OF_TYPE]
    assert 1 not in ctx.exam_vars
    assert 2 in ctx.exam_vars
    assert result.status in SOLVED


def test_split_drawing_exam_solves():
    data = make_input(
        [exam(1, 546, venue_type="DRAWING_OFFICE", groups={10: 300, 11: 246})],
        [venue(1, 145, "DRAWING_OFFICE"), venue(2, 145, "DRAWING_OFFICE")],
    )
    ctx = build_model(data)
    result = run(ctx, 10)

    assert ctx.diagnostics == []
    assert ctx.exam_vars[1].is_split
    assert result.status in SOLVED
