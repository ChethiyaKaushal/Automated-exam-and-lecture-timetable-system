"""Venue rules of the CP-SAT solver.

The venue variables live in the same model as the exam variables, so one solve picks the exam times
and the venues together. Each exam part gets one optional interval per allowed venue, starting at
part.start_index (slot_index order) and lasting exam.slot_count slots. Several exams may share a
venue at the same time while their students fit in its exam capacity.
"""

from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from app.schemas.solver_input import Exam, Venue, VenueType
from app.schemas.solver_output import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticSource,
    GroupAllocation,
    VenueAllocation,
)
from app.solver.exam_constraints import slot_index
from app.solver.model import SolverContext

# Venue types an exam without requiredVenueType may use (pending team confirmation).
UNTYPED_EXAM_VENUE_TYPES = {VenueType.LECTURE_HALL, VenueType.AUDITORIUM, VenueType.LECTURE_THEATRE}


@dataclass
class VenueVars:
    """Venue variables, used later to read the solution."""

    # (requirement_id, part, venue_id) -> True if the part uses this venue
    use: dict[tuple[int, int, int], cp_model.IntVar] = field(default_factory=dict)
    # (requirement_id, part, venue_id) -> students of the part in this venue
    alloc: dict[tuple[int, int, int], cp_model.IntVar] = field(default_factory=dict)
    # (requirement_id, part, group_id, venue_id) -> students of the group in this venue
    group_alloc: dict[tuple[int, int, int, int], cp_model.IntVar] = field(default_factory=dict)
    # requirement_id -> venue_ids the exam may use
    allowed_venues: dict[int, list[int]] = field(default_factory=dict)


# ---------- Helpers ----------


def allowed_venue_ids(ctx: SolverContext, exam: Exam) -> list[int]:
    """The fixed venues of the exam, or else every venue of an UNTYPED_EXAM_VENUE_TYPES type."""
    # The schema guarantees: requiredVenueType <=> a fixed assignment with venues of exactly that type.
    fixed = next((f for f in ctx.data.fixed_assignments if f.requirement_id == exam.requirement_id), None)
    if fixed is not None:
        return list(fixed.venue_ids)
    return [venue.venue_id for venue in ctx.data.venues if venue.venue_type in UNTYPED_EXAM_VENUE_TYPES]


def _unavailable_ranges(venue: Venue, index: dict[int, int]) -> list[tuple[int, int]]:
    """Merges the venue's unavailable slots into (start_index, length) ranges."""
    indexes = sorted(index[slot_id] for slot_id in venue.unavailable_timeslot_ids)
    ranges: list[tuple[int, int]] = []
    for position in indexes:
        if ranges and ranges[-1][0] + ranges[-1][1] == position:
            ranges[-1] = (ranges[-1][0], ranges[-1][1] + 1)
        else:
            ranges.append((position, 1))
    return ranges


# ---------- Precheck ----------


def _diagnostic(code: DiagnosticCode, exam: Exam, message: str, details: dict | None = None) -> Diagnostic:
    return Diagnostic(
        code=code,
        source=DiagnosticSource.SOLVER,
        message=message,
        requirement_ids=[exam.requirement_id],
        details=details or {},
    )


def precheck_venues(ctx: SolverContext) -> list[Diagnostic]:
    """Checks the venues of every exam in ctx.exam_vars; at most one diagnostic per exam."""
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    diagnostics = []
    for rid, exam_vars in ctx.exam_vars.items():
        exam = exams[rid]
        allowed = allowed_venue_ids(ctx, exam)
        if not allowed:
            diagnostics.append(_diagnostic(
                DiagnosticCode.NO_VENUE_OF_TYPE, exam,
                f"{exam.module_code} has no lecture hall, auditorium or lecture theatre to use.",
            ))
            continue
        capacity = sum(venues[venue_id].exam_capacity for venue_id in allowed)
        students = max(part.student_count for part in exam_vars.parts.values())
        if capacity < students:
            diagnostics.append(_diagnostic(
                DiagnosticCode.CAPACITY_TOO_SMALL, exam,
                f"{exam.module_code} needs {students} seats but its venues seat only {capacity}.",
                {"students": students, "capacity": capacity},
            ))
    return diagnostics


# ---------- Constraints ----------


def add_venue_constraints(ctx: SolverContext, min_students_per_venue: int = 1) -> None:
    """Adds the venue rules for every exam part and stores the variables in ctx.venue_vars."""
    model = ctx.model
    index = slot_index(ctx)
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    # Exams named in ctx.diagnostics (e.g. by precheck_venues) get no venue variables.
    skipped = {rid for diagnostic in ctx.diagnostics for rid in diagnostic.requirement_ids}
    vars_ = VenueVars()

    # Per venue: the intervals and student counts that share it.
    intervals: dict[int, list[cp_model.IntervalVar]] = {venue_id: [] for venue_id in venues}
    demands: dict[int, list] = {venue_id: [] for venue_id in venues}

    for rid, exam_vars in ctx.exam_vars.items():
        if rid in skipped:
            continue
        exam = exams[rid]
        allowed = allowed_venue_ids(ctx, exam)
        vars_.allowed_venues[rid] = allowed

        for p, part in exam_vars.parts.items():
            for venue_id in allowed:
                capacity = venues[venue_id].exam_capacity
                name = f"exam{rid}_part{p}_venue{venue_id}"
                use = model.new_bool_var(f"use_{name}")
                limit = min(capacity, part.student_count)
                alloc = model.new_int_var(0, limit, f"alloc_{name}")
                vars_.use[rid, p, venue_id] = use
                vars_.alloc[rid, p, venue_id] = alloc

                # A venue is used exactly when it gets students.
                model.add(alloc <= limit * use)
                model.add(alloc >= min(min_students_per_venue, part.student_count) * use)

                # Group split: each group may be spread over several venues.
                group_parts = []
                for group in exam.groups:
                    group_alloc = model.new_int_var(
                        0, min(capacity, group.student_count), f"galloc_{name}_group{group.group_id}"
                    )
                    vars_.group_alloc[rid, p, group.group_id, venue_id] = group_alloc
                    group_parts.append(group_alloc)
                model.add(sum(group_parts) == alloc)

                # The part occupies the venue for all of its slots, but only if the venue is used.
                intervals[venue_id].append(model.new_optional_fixed_size_interval_var(
                    part.start_index, exam.slot_count, use, f"interval_{name}"
                ))
                demands[venue_id].append(alloc)

            # Every student of the part gets a seat.
            model.add(sum(vars_.alloc[rid, p, venue_id] for venue_id in allowed) == part.student_count)

        # A group may be split across the two parts of a split exam.
        for group in exam.groups:
            model.add(
                sum(
                    vars_.group_alloc[rid, p, group.group_id, venue_id]
                    for p in exam_vars.parts
                    for venue_id in allowed
                )
                == group.student_count
            )

    for venue_id, venue in venues.items():
        # Unavailable slots are blocked by a fixed interval that uses the full capacity.
        for start, length in _unavailable_ranges(venue, index):
            blocked = model.new_fixed_size_interval_var(start, length, f"blocked_v{venue_id}_{start}")
            intervals[venue_id].append(blocked)
            demands[venue_id].append(venue.exam_capacity)

        # Venue sharing: exams at the same time fit together in the exam capacity.
        if intervals[venue_id]:
            model.add_cumulative(intervals[venue_id], demands[venue_id], venue.exam_capacity)

    ctx.venue_vars = vars_


# ---------- Solution ----------


def extract_venue_allocations(
        ctx: SolverContext,
        solver: cp_model.CpSolver,
        requirement_id: int,
        part: int
) -> list[VenueAllocation]:
    """Reads the venue split of one exam part from a solved model, in the output schema format."""
    vars_ = ctx.venue_vars
    exam = next(e for e in ctx.data.exams if e.requirement_id == requirement_id)
    result = []
    for venue_id in vars_.allowed_venues.get(requirement_id, []):
        count = solver.value(vars_.alloc[requirement_id, part, venue_id])
        if count == 0:
            continue
        groups = [
            GroupAllocation(group_id=group.group_id, allocated_count=allocated)
            for group in exam.groups
            if (allocated := solver.value(vars_.group_alloc[requirement_id, part, group.group_id, venue_id])) > 0
        ]
        result.append(VenueAllocation(venue_id=venue_id, allocated_count=count, groups=groups))
    return result
