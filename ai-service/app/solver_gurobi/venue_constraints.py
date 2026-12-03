"""Venue rules of the Gurobi model (same rules as app/solver/venue_constraints.py).
"""

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_output import GroupAllocation, VenueAllocation
from app.solver.venue_constraints import allowed_venue_ids
from app.solver_gurobi.model import GurobiModel


# ---------- Variables ----------


def add_venue_variables(gm: GurobiModel) -> None:
    """use / alloc / group_alloc per (part, venue), and seats per (part, venue, start)."""
    ctx, model = gm.ctx, gm.model
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    skipped = {rid for diagnostic in ctx.diagnostics for rid in diagnostic.requirement_ids}
    for rid, exam_vars in ctx.exam_vars.items():
        if rid in skipped:
            continue
        exam = exams[rid]
        gm.allowed[rid] = allowed_venue_ids(ctx, exam)
        for p, part in exam_vars.parts.items():
            for v in gm.allowed[rid]:
                venue = venues[v]
                limit = min(venue.exam_capacity, part.student_count)
                name = f"{rid}_{p}_{v}"
                gm.use[rid, p, v] = model.addVar(vtype=GRB.BINARY, name=f"use_{name}")
                gm.alloc[rid, p, v] = model.addVar(vtype=GRB.INTEGER, ub=limit, name=f"alloc_{name}")
                for group in exam.groups:
                    gm.group_alloc[rid, p, group.group_id, v] = model.addVar(
                        vtype=GRB.INTEGER, ub=min(venue.exam_capacity, group.student_count),
                        name=f"galloc_{name}_{group.group_id}",
                    )
                blocked = set(venue.unavailable_timeslot_ids)
                for s in part.starts:
                    # A start that covers an unavailable slot of the venue gets no seats there.
                    ub = 0 if blocked & set(part.covered_slots[s]) else limit
                    gm.seats[rid, p, v, s] = model.addVar(vtype=GRB.INTEGER, ub=ub, name=f"seats_{name}_{s}")


# ---------- Hard rules ----------


def _add_seating(gm: GurobiModel) -> None:
    """Every student gets a seat; groups may be split over venues and over the two parts."""
    model = gm.model
    exams = {exam.requirement_id: exam for exam in gm.ctx.data.exams}
    capacity = {venue.venue_id: venue.exam_capacity for venue in gm.ctx.data.venues}
    for rid, allowed in gm.allowed.items():
        exam = exams[rid]
        parts = gm.ctx.exam_vars[rid].parts
        for p, part in parts.items():
            for v in allowed:
                use, alloc = gm.use[rid, p, v], gm.alloc[rid, p, v]
                limit = min(capacity[v], part.student_count)
                # A venue is used exactly when it gets students.
                model.addConstr(alloc <= limit * use)
                model.addConstr(alloc >= min(1, part.student_count) * use)
                model.addConstr(gp.quicksum(gm.group_alloc[rid, p, g.group_id, v] for g in exam.groups) == alloc)
                # The seats of the chosen start carry the venue's students.
                for s in part.starts:
                    model.addConstr(gm.seats[rid, p, v, s] <= limit * gm.x[rid, p, s])
                model.addConstr(gp.quicksum(gm.seats[rid, p, v, s] for s in part.starts) == alloc)
            model.addConstr(gp.quicksum(gm.alloc[rid, p, v] for v in allowed) == part.student_count)
        for group in exam.groups:
            model.addConstr(
                gp.quicksum(gm.group_alloc[rid, p, group.group_id, v] for p in parts for v in allowed)
                == group.student_count
            )


def _add_capacity(gm: GurobiModel) -> None:
    """Venue sharing: in every slot the students in a venue fit in its exam capacity."""
    capacity = {venue.venue_id: venue.exam_capacity for venue in gm.ctx.data.venues}
    in_slot: dict[tuple[int, int], list] = {}
    for (rid, p, v, s), seats in gm.seats.items():
        for t in gm.ctx.exam_vars[rid].parts[p].covered_slots[s]:
            in_slot.setdefault((v, t), []).append(seats)
    for (v, _), seats in in_slot.items():
        if len(seats) > 1:  # one variable alone is already bounded by the capacity
            gm.model.addConstr(gp.quicksum(seats) <= capacity[v])


def _add_fixed_venue_day_reservation(gm: GurobiModel) -> None:
    """V-4: on the day of an exam with fixed venues, the fixed venues it uses are not used by exams
    without fixed venues; on other days any exam may use them."""
    ctx, model = gm.ctx, gm.model
    capacity = {venue.venue_id: venue.exam_capacity for venue in ctx.data.venues}
    fixed = {f.requirement_id: f.venue_ids for f in ctx.data.fixed_assignments}
    for owner, reserved in fixed.items():
        if owner not in gm.allowed:
            continue
        for v in reserved:
            owner_uses = [gm.use[owner, p, v] for p in ctx.exam_vars[owner].parts if (owner, p, v) in gm.use]
            if not owner_uses:
                continue
            used = model.addVar(vtype=GRB.BINARY, name=f"v4_used_{owner}_{v}")
            for owner_use in owner_uses:
                model.addConstr(used >= owner_use)
            for d in gm.days_of[owner]:
                reserved_today = model.addVar(vtype=GRB.BINARY, name=f"v4_{owner}_{v}_{d}")
                model.addConstr(reserved_today >= gm.day[owner, d] + used - 1)
                for rid in gm.allowed:
                    if rid in fixed:
                        continue
                    for p, part in ctx.exam_vars[rid].parts.items():
                        seats = [
                            gm.seats[rid, p, v, s] for s in part.starts
                            if ctx.day_index[s] == d and (rid, p, v, s) in gm.seats
                        ]
                        if seats:
                            model.addConstr(gp.quicksum(seats) <= capacity[v] * (1 - reserved_today))


def add_venue_constraints(gm: GurobiModel) -> None:
    """Seating, venue capacity per slot (with unavailable slots) and V-4."""
    _add_seating(gm)
    _add_capacity(gm)
    _add_fixed_venue_day_reservation(gm)


# ---------- Solution ----------


def extract_venue_allocations(gm: GurobiModel, requirement_id: int, part: int) -> list[VenueAllocation]:
    """Venues with students for one exam part, with their groups, in the output schema format."""
    exam = next(e for e in gm.ctx.data.exams if e.requirement_id == requirement_id)
    result = []
    for v in gm.allowed.get(requirement_id, []):
        count = round(gm.alloc[requirement_id, part, v].X)
        if count == 0:
            continue
        groups = [
            GroupAllocation(group_id=group.group_id, allocated_count=allocated)
            for group in exam.groups
            if (allocated := round(gm.group_alloc[requirement_id, part, group.group_id, v].X)) > 0
        ]
        result.append(VenueAllocation(venue_id=v, allocated_count=count, groups=groups))
    return result
