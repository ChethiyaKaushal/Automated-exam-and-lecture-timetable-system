"""Venue soft rules VS-1..VS-5, solved end to end with both solvers (CP-SAT and Gurobi).

Each test has an input where the venue soft rule decides between timetables that are all valid
(every hard rule holds in all of them).
"""

import pytest

from app.schemas import SolverInput, SolverOutput
from app.schemas.solver_output import SolveStatus
from app.solver import solve as solve_cp_sat
from app.solver.venue_constraints import venue_priority

gp = pytest.importorskip("gurobipy")
from app.solver_gurobi import solve_gurobi  # noqa: E402

SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)
SOLVERS = {"cp-sat": solve_cp_sat, "gurobi": solve_gurobi}


# ---------- Input builders ----------


def make_input(exams, venues, days=1, conflict_pairs=()) -> SolverInput:
    """`days` days from 2026-12-01, each with one morning session 09:00-12:30 (slots of 30 minutes).
    Slot ids per day: day 1 = 1..7, day 2 = 8..14, ..."""
    slots = []
    for day in range(days):
        for i in range(7):
            minutes = 9 * 60 + 30 * i
            slots.append({
                "timeslotId": len(slots) + 1,
                "date": f"2026-12-{day + 1:02d}",
                "startTime": f"{minutes // 60:02d}:{minutes % 60:02d}",
                "endTime": f"{(minutes + 30) // 60:02d}:{(minutes + 30) % 60:02d}",
            })
    return SolverInput.model_validate({
        "periodId": 1,
        "exams": exams,
        "timeslots": slots,
        "venues": venues,
        "conflictPairs": list(conflict_pairs),
    })


def exam(rid, groups, duration=60):
    return {
        "requirementId": rid,
        "moduleId": rid,
        "moduleCode": f"M{rid}",
        "moduleName": f"Module {rid}",
        "curriculum": "C-23",
        "durationMinutes": duration,
        "requiredVenueType": None,
        "studentCount": sum(groups.values()),
        "groups": [{"groupId": gid, "studentCount": count} for gid, count in groups.items()],
    }


# The priorities from Malsha's table, as the admin would set them in the database.
TYPE_PRIORITY = {"DRAWING_OFFICE": 1, "COMPUTER_CENTER": 2, "AUDITORIUM": 3, "LECTURE_THEATRE": 4, "LECTURE_HALL": 5}


def venue(vid, capacity, venue_type="LECTURE_HALL", unavailable=(), priority=None):
    return {
        "venueId": vid,
        "venueName": f"V{vid}",
        "venueType": venue_type,
        "examCapacity": capacity,
        "priority": TYPE_PRIORITY[venue_type] if priority is None else priority,
        "unavailableTimeslotIds": list(unavailable),
    }


def different_days(first, second):
    return {
        "firstRequirementId": first,
        "secondRequirementId": second,
        "conflictType": "DIFFERENT_DAY",
        "firstHasProperStudents": True,
        "secondHasProperStudents": True,
    }


def run(solver_name: str, data: SolverInput) -> SolverOutput:
    output = SOLVERS[solver_name](data, 20)
    assert output.status in SOLVED
    return output


def venues_of(output: SolverOutput, rid: int) -> list[int]:
    return sorted(
        v.venue_id for a in output.assignments if a.requirement_id == rid for v in a.venues
    )


def groups_in_venue(output: SolverOutput, venue_id: int) -> list[int]:
    return sorted(
        g.group_id for a in output.assignments for v in a.venues if v.venue_id == venue_id for g in v.groups
    )


# ---------- VS-1 venue priority ----------


def test_priority_comes_from_the_venue_not_its_type():
    data = make_input(
        [exam(1, {1: 10})],
        [venue(1, 10, "DRAWING_OFFICE", priority=4), venue(2, 10, "LECTURE_HALL", priority=2)],
    )
    assert [venue_priority(v) for v in data.venues] == [4, 2]


@pytest.mark.parametrize("solver", SOLVERS)
def test_database_priority_decides_between_venues_of_the_same_type(solver):
    # Two lecture halls of the same size: only their priority in the database differs.
    data = make_input([exam(1, {10: 80})], [venue(1, 100, priority=3), venue(2, 100, priority=1)])
    assert venues_of(run(solver, data), 1) == [2]


@pytest.mark.parametrize("solver", SOLVERS)
def test_database_priority_overrides_the_venue_type(solver):
    # The admin ranked this lecture hall above the drawing office.
    data = make_input(
        [exam(1, {10: 80})],
        [venue(1, 100, "DRAWING_OFFICE", priority=5), venue(2, 100, "LECTURE_HALL", priority=1)],
    )
    assert venues_of(run(solver, data), 1) == [2]


@pytest.mark.parametrize("solver", SOLVERS)
def test_priority_prefers_drawing_office_over_a_hall_of_the_same_size(solver):
    data = make_input([exam(1, {10: 80})], [venue(1, 100, "LECTURE_HALL"), venue(2, 100, "DRAWING_OFFICE")])
    assert venues_of(run(solver, data), 1) == [2]


@pytest.mark.parametrize("solver", SOLVERS)
def test_priority_orders_every_type(solver):
    # Same capacity everywhere: only VS-1 decides. COMPUTER_CENTER beats the three lower types.
    data = make_input(
        [exam(1, {10: 80})],
        [venue(1, 100, "LECTURE_HALL"), venue(2, 100, "LECTURE_THEATRE"),
         venue(3, 100, "AUDITORIUM"), venue(4, 100, "COMPUTER_CENTER")],
    )
    assert venues_of(run(solver, data), 1) == [4]


# ---------- VS-2 group size and venue capacity ----------


@pytest.mark.parametrize("solver", SOLVERS)
def test_small_group_gets_a_small_venue_not_a_big_one(solver):
    # 50 students: the 300-seat auditorium has the better priority, but would leave 250 seats empty.
    data = make_input([exam(1, {10: 50})], [venue(1, 300, "AUDITORIUM"), venue(2, 60, "LECTURE_HALL")])
    assert venues_of(run(solver, data), 1) == [2]


# CP-SAT only: for Gurobi the priority-5 hall is a reserve venue (P3), so the drawing office wins.
@pytest.mark.parametrize("solver", ["cp-sat"])
def test_drawing_office_is_not_given_to_a_small_group_just_for_its_priority(solver):
    data = make_input([exam(1, {10: 40})], [venue(1, 145, "DRAWING_OFFICE"), venue(2, 50, "LECTURE_HALL")])
    assert venues_of(run(solver, data), 1) == [2]


# ---------- VS-3 group separation ----------


@pytest.mark.parametrize("solver", SOLVERS)
def test_group_is_kept_together_in_one_venue(solver):
    # 120 students fit in V1 (140); V2 + V3 (70 + 70) have the same seats but split the group.
    data = make_input([exam(1, {10: 120})], [venue(1, 140), venue(2, 70), venue(3, 70)])
    assert venues_of(run(solver, data), 1) == [1]


# CP-SAT only: Gurobi's R4 fills one venue instead (see test_gurobi.py).
@pytest.mark.parametrize("solver", ["cp-sat"])
def test_two_groups_of_one_exam_get_separate_venues(solver):
    # COM (60) and ELEC (60) fit together in V1 (140), but V2 and V3 keep them apart.
    data = make_input([exam(1, {10: 60, 11: 60})], [venue(1, 140), venue(2, 70), venue(3, 70)])
    output = run(solver, data)
    assert venues_of(output, 1) == [2, 3]
    assert groups_in_venue(output, 2) != groups_in_venue(output, 3)


# CP-SAT only: Gurobi has no exam-mix penalty, exams may share a venue (see test_gurobi.py).
@pytest.mark.parametrize("solver", ["cp-sat"])
def test_two_exams_at_the_same_time_do_not_share_a_venue(solver):
    # One session only, so both exams are at 09:00. Both fit in V1, but V2 and V3 keep them apart.
    data = make_input([exam(1, {10: 60}), exam(2, {20: 60})], [venue(1, 140), venue(2, 70), venue(3, 70)])
    output = run(solver, data)
    assert not set(venues_of(output, 1)) & set(venues_of(output, 2))


@pytest.mark.parametrize("solver", SOLVERS)
def test_group_is_split_only_when_no_venue_is_big_enough(solver):
    data = make_input([exam(1, {10: 200})], [venue(1, 145), venue(2, 145)])
    output = run(solver, data)
    assert venues_of(output, 1) == [1, 2]
    assert sum(v.allocated_count for a in output.assignments for v in a.venues) == 200


# ---------- VS-4 capacity utilisation ----------


@pytest.mark.parametrize("solver", SOLVERS)
def test_one_venue_that_fits_beats_two_smaller_ones(solver):
    data = make_input([exam(1, {10: 150})], [venue(1, 160), venue(2, 100), venue(3, 100)])
    assert venues_of(run(solver, data), 1) == [1]


@pytest.mark.parametrize("solver", SOLVERS)
def test_exams_share_a_venue_when_separate_venues_would_waste_many_seats(solver):
    # Separate venues would open 300 more seats (cost 300 > mixing cost 150), so they share V1.
    data = make_input([exam(1, {10: 20}), exam(2, {20: 20})], [venue(1, 60), venue(2, 300)])
    output = run(solver, data)
    assert venues_of(output, 1) == venues_of(output, 2) == [1]


# ---------- VS-5 same venue over the period ----------


@pytest.mark.parametrize("solver", SOLVERS)
def test_group_keeps_its_venue_on_every_exam_day(solver):
    # Group 10 sits two exams on different days. V1 (60) is closed on day 2, so day 2 must use V2 (70).
    # On day 1, V1 alone would open 10 fewer seats, but VS-5 keeps the group in V2 on both days.
    day_2 = list(range(8, 15))
    data = make_input(
        [exam(1, {10: 50}), exam(2, {10: 50})],
        [venue(1, 60, unavailable=day_2), venue(2, 70)],
        days=2,
        conflict_pairs=[different_days(1, 2)],
    )
    output = run(solver, data)
    assert venues_of(output, 1) == venues_of(output, 2) == [2]


# ---------- Hard rules still hold ----------


@pytest.mark.parametrize("solver", SOLVERS)
def test_soft_rules_never_break_capacity_or_seating(solver):
    data = make_input(
        [exam(1, {10: 200, 11: 75}), exam(2, {20: 50}), exam(3, {30: 120})],
        [venue(1, 145, "DRAWING_OFFICE"), venue(2, 145, "DRAWING_OFFICE"), venue(3, 140),
         venue(4, 80), venue(5, 300, "AUDITORIUM")],
    )
    output = run(solver, data)
    capacity = {v.venue_id: v.exam_capacity for v in data.venues}
    seated: dict[int, int] = {}
    for a in output.assignments:
        assert sum(v.allocated_count for v in a.venues) == a.student_count
        for v in a.venues:
            seated[v.venue_id] = seated.get(v.venue_id, 0) + v.allocated_count
    # One session only, so every exam is at the same time.
    assert all(seated[v] <= capacity[v] for v in seated)
