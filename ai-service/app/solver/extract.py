"""Reads the solved model back into output Assignments."""

from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from app.schemas.solver_output import Assignment
from app.solver.model import SolverContext
from app.solver.venue_constraints import extract_venue_allocations


def extract_assignments(ctx: SolverContext, solver: cp_model.CpSolver) -> list[Assignment]:
    """One Assignment per exam part (a split drawing exam gives two), sorted by time."""
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    assignments = []
    for rid, exam_vars in ctx.exam_vars.items():
        exam = exams[rid]
        for part in exam_vars.parts.values():
            start = next(slot_id for slot_id, chosen in part.starts.items() if solver.value(chosen) == 1)
            slot = ctx.slot_by_id[start]
            # The exam ends after its duration, not at the end of its last slot (165 min -> 10:45).
            end = datetime.combine(slot.date, slot.start_time) + timedelta(minutes=exam.duration_minutes)
            assignments.append(Assignment(
                requirement_id=rid,
                part=part.part,
                student_count=part.student_count,
                date=slot.date,
                start_time=slot.start_time,
                end_time=end.time(),
                start_timeslot_id=start,
                timeslot_ids=part.covered_slots[start],
                venues=extract_venue_allocations(ctx, solver, rid, part.part),
            ))
    return sorted(assignments, key=lambda a: (a.date, a.start_time, a.requirement_id, a.part))
