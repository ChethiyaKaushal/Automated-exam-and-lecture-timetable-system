"""Reads the solved Gurobi model back into output Assignments (same format as app/solver/extract.py)."""

from datetime import datetime, timedelta

from app.schemas.solver_output import Assignment
from app.solver_gurobi.model import GurobiModel
from app.solver_gurobi.venue_constraints import extract_venue_allocations


def extract_assignments(gm: GurobiModel) -> list[Assignment]:
    """One Assignment per exam part (a split drawing exam gives two), sorted by time."""
    ctx = gm.ctx
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    assignments = []
    for rid, exam_vars in ctx.exam_vars.items():
        for part in exam_vars.parts.values():
            start = next(s for s in part.starts if gm.x[rid, part.part, s].X > 0.5)
            slot = ctx.slot_by_id[start]
            end = datetime.combine(slot.date, slot.start_time) + timedelta(minutes=exams[rid].duration_minutes)
            assignments.append(Assignment(
                requirement_id=rid,
                part=part.part,
                student_count=part.student_count,
                date=slot.date,
                start_time=slot.start_time,
                end_time=end.time(),
                start_timeslot_id=start,
                timeslot_ids=part.covered_slots[start],
                venues=extract_venue_allocations(gm, rid, part.part),
            ))
    return sorted(assignments, key=lambda a: (a.date, a.start_time, a.requirement_id, a.part))
