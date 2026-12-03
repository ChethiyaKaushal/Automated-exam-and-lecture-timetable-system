"""Venue rules of the CP-SAT solver.

The venue variables live in the same model as the exam variables, so one solve picks the exam times
and the venues together. Each exam part gets one optional interval per allowed venue, starting at
part.start_index (slot_index order) and lasting exam.slot_count slots. Several exams may share a
venue at the same time while their students fit in its exam capacity.
V-4: on the day of an exam with fixed venues, the fixed venues it actually uses are kept for exams with
fixed venues; exams without fixed venues may use them on other days.

Venue soft rules (add_venue_soft_rules), all below the exam soft rules S-a..S-c:
  VS-1 venue priority by venue type (DRAWING_OFFICE best, LECTURE_HALL last)
  VS-2/VS-4 open as few seats as possible: a small group gets a small venue, fewer venues per exam
  VS-3 keep each student group in one venue, and do not mix groups or exams in one venue
  VS-5 give a student group the same venue on all its exam days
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

# An exam without requiredVenueType may use any venue; an exam with one uses only its fixed venues.
UNTYPED_EXAM_VENUE_TYPES = set(VenueType)

# VS-1: preferred venue types, 1 = most preferred. DO1 and DO2 share the same priority.
VENUE_TYPE_PRIORITY = {
    VenueType.DRAWING_OFFICE: 1,
    VenueType.COMPUTER_CENTER: 2,
    VenueType.AUDITORIUM: 3,
    VenueType.LECTURE_THEATRE: 4,
    VenueType.LECTURE_HALL: 5,
}


@dataclass(frozen=True)
class VenueSoftWeights:
    """Penalty per unit of each venue soft rule. One open seat costs `seat`, so the others read in seats:
    splitting a group once costs as much as 300 empty seats, one step down in priority as 10."""

    split: int = 300        # VS-3 each extra venue a student group of one exam part is spread over
    mix: int = 150          # VS-3 each extra exam or student group sharing one venue in one session
    consistency: int = 30   # VS-5 each extra venue a student group uses over the whole period
    priority: int = 10      # VS-1 each priority step below the best type, per venue used by an exam part
    seat: int = 1           # VS-2/VS-4 each seat of a venue opened in a session (empty seats + students)


VENUE_SOFT_WEIGHTS = VenueSoftWeights()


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


def venue_priority(venue: Venue) -> int:
    """VS-1 priority of the venue's type (1 = most preferred)."""
    return VENUE_TYPE_PRIORITY.get(venue.venue_type, max(VENUE_TYPE_PRIORITY.values()))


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
        source=DiagnosticSource.PRECHECK,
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
                f"{exam.module_code} has no venue to use.",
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
    _add_fixed_venue_day_reservation(ctx, vars_)


def _add_fixed_venue_day_reservation(ctx: SolverContext, vars_: VenueVars) -> None:
    """V-4: on the day of an exam with fixed venues (e.g. a drawing exam), the fixed venues it
    actually uses are only for exams with fixed venues; on other days any exam may use them."""
    model = ctx.model
    fixed = {f.requirement_id: set(f.venue_ids) for f in ctx.data.fixed_assignments}
    for owner_id, reserved in fixed.items():
        owner = ctx.exam_vars.get(owner_id)
        if owner is None:
            continue
        owner_on_day: dict[int, list] = {}
        for start, chosen in owner.parts[1].starts.items():
            owner_on_day.setdefault(ctx.day_index[start], []).append(chosen)
        for venue_id in reserved:
            # The owner uses this venue in any of its parts (both parts are on the same day).
            owner_uses = [
                vars_.use[owner_id, p, venue_id] for p in owner.parts if (owner_id, p, venue_id) in vars_.use
            ]
            for rid, exam in ctx.exam_vars.items():
                if rid in fixed:
                    continue
                for p, part in exam.parts.items():
                    use = vars_.use.get((rid, p, venue_id))
                    if use is None:
                        continue
                    for start, chosen in part.starts.items():
                        for owner_start in owner_on_day.get(ctx.day_index[start], []):
                            for owner_use in owner_uses:
                                # X on that day, owner on that day and owner uses the venue → X does not use it
                                model.add_bool_or([~use, ~chosen, ~owner_start, ~owner_use])


# ---------- Soft rules ----------


def add_venue_soft_rules(ctx: SolverContext, weights: VenueSoftWeights = VENUE_SOFT_WEIGHTS) -> None:
    """Adds the venue soft rules VS-1..VS-5 as penalty terms in ctx.venue_objective_terms.

    They are minimised after the exam soft rules (see model.run), so they never make S-a..S-c worse.
    Every exam starts at the first slot of a session, so "same session" is "same start slot s".
    """
    model, vars_ = ctx.model, ctx.venue_vars
    if vars_ is None or not vars_.use:
        return
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    terms: list = []

    # VS-1: priority of every venue an exam part uses.
    for (rid, p, venue_id), use in vars_.use.items():
        steps = venue_priority(venues[venue_id]) - 1
        if steps:
            terms.append(weights.priority * steps * use)

    # here[rid, p, v, s] = the part uses venue v and starts at s (it sits in v during session s).
    here_by_session: dict[tuple[int, int], list] = {}
    for (rid, p, venue_id), use in vars_.use.items():
        for start, chosen in ctx.exam_vars[rid].parts[p].starts.items():
            here = model.new_bool_var(f"here_{rid}_{p}_{venue_id}_{start}")
            model.add(here >= use + chosen - 1)
            here_by_session.setdefault((venue_id, start), []).append(here)

    for (venue_id, start), parts_here in here_by_session.items():
        # VS-2/VS-4: a venue open in a session costs its whole capacity, so small groups get small
        # venues, and filling an open venue is cheaper than opening another one.
        is_open = model.new_bool_var(f"open_{venue_id}_{start}")
        for here in parts_here:
            model.add_implication(here, is_open)
        terms.append(weights.seat * venues[venue_id].exam_capacity * is_open)
        # VS-3: more than one exam in the venue in the same session.
        if len(parts_here) > 1:
            extra = model.new_int_var(0, len(parts_here) - 1, f"mixed_exams_{venue_id}_{start}")
            model.add(extra >= sum(parts_here) - 1)
            terms.append(weights.mix * extra)

    group_size = {
        (exam.requirement_id, group.group_id): group.student_count
        for exam in ctx.data.exams for group in exam.groups
    }
    # group_here[rid, p, g, v] = 1 if group g of the part has students in venue v.
    group_here: dict[tuple[int, int, int, int], cp_model.IntVar] = {}
    for (rid, p, group_id, venue_id), group_alloc in vars_.group_alloc.items():
        present = model.new_bool_var(f"group_here_{rid}_{p}_{group_id}_{venue_id}")
        limit = min(venues[venue_id].exam_capacity, group_size[rid, group_id])
        model.add(group_alloc <= limit * present)
        group_here[rid, p, group_id, venue_id] = present

    by_group_part: dict[tuple[int, int, int], list] = {}
    by_part_venue: dict[tuple[int, int, int], list] = {}
    group_venue: dict[tuple[int, int], cp_model.IntVar] = {}
    for (rid, p, group_id, venue_id), present in group_here.items():
        by_group_part.setdefault((rid, p, group_id), []).append(present)
        by_part_venue.setdefault((rid, p, venue_id), []).append(present)
        # VS-5: the venues a group uses over the whole period.
        if (group_id, venue_id) not in group_venue:
            group_venue[group_id, venue_id] = model.new_bool_var(f"group_venue_{group_id}_{venue_id}")
        model.add_implication(present, group_venue[group_id, venue_id])

    # VS-3: a group spread over several venues (the first venue is free).
    for present in by_group_part.values():
        terms.append(weights.split * (sum(present) - 1))
    # VS-3: several groups of one exam part in the same venue (the venue is used, so this is >= 0).
    for (rid, p, venue_id), present in by_part_venue.items():
        if len(present) > 1:
            terms.append(weights.mix * (sum(present) - vars_.use[rid, p, venue_id]))
    # VS-5: each group uses one venue for free, every other venue costs.
    terms.extend(weights.consistency * used for used in group_venue.values())

    ctx.venue_objective_terms = terms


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
