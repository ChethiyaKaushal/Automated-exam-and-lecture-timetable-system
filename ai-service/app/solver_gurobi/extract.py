"""Reads the two solved stages back into output Assignments (same format as app/solver/extract.py)."""

from datetime import datetime, timedelta

from app.schemas.solver_output import Assignment, VenueAllocation
from app.solver_gurobi.model import GurobiModel


def read_fixed_starts(gm: GurobiModel) -> None:
    """Stage 1: the chosen start of every part, into gm.fixed_start."""
    for (rid, p, s), x in gm.x.items():
        if x.X > 0.5:
            gm.fixed_start[rid, p] = s


def extract_assignments(
        gm: GurobiModel, venues: dict[tuple[int, int], list[VenueAllocation]],
) -> list[Assignment]:
    """One Assignment per exam part (a split drawing exam gives two), sorted by time.
    Start, end and timeslots come from stage 1; venues from the stage-2 session models."""
    ctx = gm.ctx
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    assignments = []
    for (rid, p), start in gm.fixed_start.items():
        part = ctx.exam_vars[rid].parts[p]
        slot = ctx.slot_by_id[start]
        end = datetime.combine(slot.date, slot.start_time) + timedelta(minutes=exams[rid].duration_minutes)
        assignments.append(Assignment(
            requirement_id=rid,
            part=p,
            student_count=part.student_count,
            date=slot.date,
            start_time=slot.start_time,
            end_time=end.time(),
            start_timeslot_id=start,
            timeslot_ids=part.covered_slots[start],
            venues=venues.get((rid, p), []),
        ))
    return sorted(assignments, key=lambda a: (a.date, a.start_time, a.requirement_id, a.part))
