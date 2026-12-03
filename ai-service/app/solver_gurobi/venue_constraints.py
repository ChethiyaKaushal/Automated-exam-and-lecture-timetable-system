"""Venue rules of the Gurobi model (same rules as app/solver/venue_constraints.py).

The venue soft rules VS-1..VS-5 go into gm.soft["venue"], the last level of the hierarchical objective,
so they never make the exam soft rules S-a..S-c worse.
"""

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_output import GroupAllocation, VenueAllocation
from app.solver.venue_constraints import (
    VENUE_SOFT_WEIGHTS,
    VenueSoftWeights,
    allowed_venue_ids,
    venue_priority,
)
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
    """Seating, venue capacity per slot (with unavailable slots), V-4 and the venue soft rules."""
    _add_seating(gm)
    _add_capacity(gm)
    _add_fixed_venue_day_reservation(gm)
    _add_soft_rules(gm)


# ---------- Soft rules ----------


def _add_soft_rules(gm: GurobiModel, weights: VenueSoftWeights = VENUE_SOFT_WEIGHTS) -> None:
    """VS-1..VS-5 (same penalties as app/solver/venue_constraints.add_venue_soft_rules) in gm.soft["venue"].
    Every exam starts at the first slot of a session, so "same session" is "same start slot s"."""
    if not gm.use:
        return
    ctx, model = gm.ctx, gm.model
    model.update()  # makes the upper bounds (UB) of the variables readable
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    terms = []

    # VS-1: priority of every venue an exam part uses.
    for (rid, p, v), use in gm.use.items():
        steps = venue_priority(venues[v]) - 1
        if steps:
            terms.append(weights.priority * steps * use)

    # here = the part sits in venue v during session s (its seats there are positive).
    here_by_session: dict[tuple[int, int], list] = {}
    for (rid, p, v, s), seats in gm.seats.items():
        if seats.UB == 0:  # the start covers an unavailable slot of the venue
            continue
        here = model.addVar(vtype=GRB.BINARY, name=f"here_{rid}_{p}_{v}_{s}")
        model.addConstr(seats <= seats.UB * here)
        here_by_session.setdefault((v, s), []).append(here)

    for (v, s), parts_here in here_by_session.items():
        # VS-2/VS-4: a venue open in a session costs its whole capacity.
        is_open = model.addVar(vtype=GRB.BINARY, name=f"open_{v}_{s}")
        for here in parts_here:
            model.addConstr(is_open >= here)
        terms.append(weights.seat * venues[v].exam_capacity * is_open)
        # VS-3: more than one exam in the venue in the same session.
        if len(parts_here) > 1:
            extra = model.addVar(lb=0, ub=len(parts_here) - 1, name=f"mixed_exams_{v}_{s}")
            model.addConstr(extra >= gp.quicksum(parts_here) - 1)
            terms.append(weights.mix * extra)

    by_group_part: dict[tuple[int, int, int], list] = {}
    by_part_venue: dict[tuple[int, int, int], list] = {}
    group_venue: dict[tuple[int, int], gp.Var] = {}
    for (rid, p, g, v), group_alloc in gm.group_alloc.items():
        present = model.addVar(vtype=GRB.BINARY, name=f"group_here_{rid}_{p}_{g}_{v}")
        model.addConstr(group_alloc <= group_alloc.UB * present)
        by_group_part.setdefault((rid, p, g), []).append(present)
        by_part_venue.setdefault((rid, p, v), []).append(present)
        # VS-5: the venues a group uses over the whole period.
        if (g, v) not in group_venue:
            group_venue[g, v] = model.addVar(vtype=GRB.BINARY, name=f"group_venue_{g}_{v}")
        model.addConstr(group_venue[g, v] >= present)

    # VS-3: a group spread over several venues (the first venue is free).
    for present in by_group_part.values():
        terms.append(weights.split * (gp.quicksum(present) - 1))
    # VS-3: several groups of one exam part in the same venue.
    for (rid, p, v), present in by_part_venue.items():
        if len(present) > 1:
            terms.append(weights.mix * (gp.quicksum(present) - gm.use[rid, p, v]))
    # VS-5: each group uses one venue for free, every other venue costs.
    terms.extend(weights.consistency * used for used in group_venue.values())

    gm.soft["venue"] = gp.quicksum(terms)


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
