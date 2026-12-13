"""Venue rules of the Gurobi solver, in two stages.

The hard venue rules (seating, capacity per venue and slot, unavailable venues, fixed venues, V-4) match
app/solver/venue_constraints.py. The stage-2 soft rules below (P3, A, B, R1-R7) are Gurobi-only; the CP-SAT
solver keeps its own soft rules VS-1..VS-5 (VenueSoftWeights).

Stage 1 (timetable model): no per-venue seats, only total capacity per timeslot (add_session_capacity),
  with a small reservation of fixed venues per fixed-venue exam and day, so V-4 always has room in stage 2,
  and a count of venues for big exams (rule 4): the big exams of a slot fit in the free, unreserved venues,
  each with venues of its own. Rule 4 is a necessary check only (it assumes the largest venues), so stage-2
  Rule A stays as a soft safety net.
Stage 2 (one small model per session, starts already fixed): seating, capacity per venue and slot, V-4 and
  the venue soft rules below (build_session_venue_model). Sessions are solved in time order; on a day
  with a fixed-venue exam its sessions go first, so the fixed venues it really uses are known (V-4).

Stage-2 soft rules, one weighted objective (StageTwoWeights), highest weight first:
  P3     a reserve venue (priority >= RESERVE_PRIORITY) is a last resort: opening it costs reserve
  A      a big exam part (> SHARED_VENUE_LIMIT) has its venue to itself: two big parts of different shared
         groups (an exam without one is its own group) in one venue cost big_mix
  R4     fill a venue before using the next: at most one venue of an exam part is not full
  B      when a part uses several venues, the better venue (priority, then capacity, then id) is full,
         so the not-full venue is the worst one
  R5     members of a shared exam group sit in the venues of the largest member
  R4     (split) a student group spread over several venues
  R6     a small exam (<= SHARED_VENUE_LIMIT) does not open a venue for itself alone;
  R6b    neither does a small piece (<= SHARED_VENUE_LIMIT students) of a big exam part
  R7     a batch (group_id) keeps its venues over the period, with a look-ahead to its later sessions
  R3     fewest empty seats: an open venue costs its whole capacity
  R1/R2  big exams get the best venues: priority steps per seated student
Every exam part is either big or small; small parts may join any venue with free seats. Stage 1 still
counts reserve venues, so stage 2 can always seat everyone. Output venues of a part are in fill order
(fill_order_key).
"""

from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

from app.schemas.solver_output import GroupAllocation, VenueAllocation
from app.solver.model import SolverContext
from app.solver.venue_constraints import allowed_venue_ids, venue_priority
from app.solver_gurobi.model import GurobiModel, SessionVenueModel, VenueState

# One size limit: an exam part with more students is "big" (Rule A, has its venue to itself), one with this
# many or fewer is "small" (R6, joins open venues); a piece of a big part with this many or fewer is R6b.
SHARED_VENUE_LIMIT = 25
# A venue with this priority is a main venue (P1), used before the others.
MAIN_PRIORITY = 1
# A venue with this priority or worse is a reserve venue (P3).
RESERVE_PRIORITY = 3


@dataclass(frozen=True)
class StageTwoWeights:
    """Penalty per unit of each stage-2 venue soft rule (Gurobi only). One open seat costs `seat`."""

    reserve: int = 5000     # P3  a reserve venue opened in the session
    big_mix: int = 1000     # A   two big exam parts of different shared groups in one venue
    partial: int = 500      # R4  each extra venue of an exam part that is not full
    fill_order: int = 400   # B   a better venue of a part not full while a worse one is used
    shared: int = 300       # R5  each venue a smaller shared member uses without the largest member
    split: int = 300        # R4  each extra venue a student group of one exam part is spread over
    main_idle: int = 250    # P1  a main venue left empty while a worse venue is open
    alone: int = 100        # R6  a small exam part (R6b: a small piece) alone in a venue
    batch: int = 50         # R7  each extra venue a batch uses over the period
    priority: float = 0.5   # R1/R2 each priority step below 1, per seated student
    seat: int = 1           # R3  each seat of a venue opened in the session


STAGE_TWO_WEIGHTS = StageTwoWeights()


def _is_free(venue, slots: list[int]) -> bool:
    """The venue is available in every one of the slots."""
    return not set(venue.unavailable_timeslot_ids) & set(slots)


def _usable(gm: GurobiModel, venue, part_key: tuple[int, int]) -> bool:
    """The part (with its stage-1 start) may use the venue: an allowed venue, free for the whole exam."""
    rid, p = part_key
    covered = gm.ctx.exam_vars[rid].parts[p].covered_slots[gm.fixed_start[part_key]]
    return venue.venue_id in gm.allowed[rid] and _is_free(venue, covered)


def fill_order_key(venue) -> tuple[int, int, int]:
    """Better venues first: lower priority number, then larger exam capacity, then lower venue id."""
    return venue_priority(venue), -venue.exam_capacity, venue.venue_id


def _fixed_ids(ctx: SolverContext) -> set[int]:
    """Exams with fixed venues (requiredVenueType)."""
    return {f.requirement_id for f in ctx.data.fixed_assignments}


# ---------- Stage 1: capacity per timeslot ----------


def add_session_capacity(gm: GurobiModel) -> None:
    """Stage-1 capacity rules for every timeslot t (students per part and slot come from x):
    1. all students in t <= capacity of the venues available in t;
    2. students of fixed-venue exams in t <= capacity of the fixed venues reserved that day;
    3. students of untyped exams in t <= capacity of the available venues that are not reserved that day;
    4. big untyped units in t (see _add_big_exam_count) need at most the venues free in t minus the venues
       reserved that day.
    A fixed-venue exam reserves venues (reserve[owner, v]) that seat each of its parts; on its day they are
    reserved (reserved_day[v, d]). A start is closed when the exam's venues free for it cannot seat the part.
    """
    ctx, model = gm.ctx, gm.model
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    skipped = {rid for diagnostic in ctx.diagnostics for rid in diagnostic.requirement_ids}
    fixed = _fixed_ids(ctx)
    for rid in ctx.exam_vars:
        if rid not in skipped:
            gm.allowed[rid] = allowed_venue_ids(ctx, exams[rid])

    untyped: dict[int, list] = {}
    typed: dict[tuple[frozenset, int], list] = {}
    for (rid, p, s), x in gm.x.items():
        if rid not in gm.allowed:
            continue
        part = ctx.exam_vars[rid].parts[p]
        covered = part.covered_slots[s]
        room = sum(venues[v].exam_capacity for v in gm.allowed[rid] if _is_free(venues[v], covered))
        if room < part.student_count:
            x.UB = 0  # its venues cannot seat the part for the whole exam
        for t in covered:
            if rid in fixed:
                typed.setdefault((frozenset(gm.allowed[rid]), t), []).append(part.student_count * x)
            else:
                untyped.setdefault(t, []).append(part.student_count * x)

    for owner in (rid for rid in gm.allowed if rid in fixed):
        for v in gm.allowed[owner]:
            gm.reserve[owner, v] = model.addVar(vtype=GRB.BINARY, name=f"reserve_{owner}_{v}")
        for p, part in ctx.exam_vars[owner].parts.items():
            for s in part.starts:
                room = gp.quicksum(
                    venues[v].exam_capacity * gm.reserve[owner, v]
                    for v in gm.allowed[owner] if _is_free(venues[v], part.covered_slots[s])
                )
                model.addConstr(part.student_count * gm.x[owner, p, s] <= room)
        for d in gm.days_of[owner]:
            for v in gm.allowed[owner]:
                if (v, d) not in gm.reserved_day:
                    gm.reserved_day[v, d] = model.addVar(vtype=GRB.BINARY, name=f"reserved_{v}_{d}")
                model.addConstr(gm.reserved_day[v, d] >= gm.reserve[owner, v] + gm.day[owner, d] - 1)

    fixed_sets = {key for key, _ in typed}
    for t in ctx.slot_by_id:
        d = ctx.day_index[t]
        available = [v for v in venues if _is_free(venues[v], [t])]
        total = sum(venues[v].exam_capacity for v in available)
        typed_here = [terms for (_, slot), terms in typed.items() if slot == t]
        # 1. everyone in the slot
        if untyped.get(t) or typed_here:
            model.addConstr(gp.quicksum(untyped.get(t, [])) + gp.quicksum(sum(typed_here, [])) <= total)
        # 2. fixed-venue exams (exams whose venues lie inside one fixed set share that set)
        for venue_set in fixed_sets:
            load = [term for (other, slot), terms in typed.items() if slot == t and other <= venue_set
                    for term in terms]
            if load:
                model.addConstr(gp.quicksum(load) <= gp.quicksum(
                    venues[v].exam_capacity * gm.reserved_day[v, d]
                    for v in venue_set if v in available and (v, d) in gm.reserved_day
                ))
        # 3. untyped exams (V-4): reserved fixed venues do not count
        if untyped.get(t):
            reserved = gp.quicksum(
                venues[v].exam_capacity * gm.reserved_day[v, d] for v in available if (v, d) in gm.reserved_day
            )
            model.addConstr(gp.quicksum(untyped[t]) <= total - reserved)

    _add_big_exam_count(gm)


def _venues_needed(students: int, capacities: list[int]) -> int | None:
    """The fewest venues that seat the students, taking the largest first; None if all of them are too few."""
    seated = 0
    for count, capacity in enumerate(sorted(capacities, reverse=True), 1):
        seated += capacity
        if seated >= students:
            return count
    return None


def _add_big_exam_count(gm: GurobiModel) -> None:
    """Rule 4: in every timeslot t of day d, the big units need at most the venues free in t minus the
    venues reserved on d:  sum of need[unit, s] * x[unit, s] (s covering t) <= free(t) - sum reserved_day[v, d].

    A unit is an untyped exam part with more than SHARED_VENUE_LIMIT students; the members of one shared exam
    group (same start by H9) form one unit with their students added, using the x of the largest member.
    Small parts join free seats and fixed-venue exams have their reservation, so neither is a unit.
    need[unit, s] = _venues_needed over the unit's venues free for the whole exam at start s. Reserve venues
    count too, so stage 1 is as wide as stage 2.
    """
    ctx, model = gm.ctx, gm.model
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    fixed = _fixed_ids(ctx)
    members_of: dict[int, tuple[int, ...]] = {}
    for group in ctx.data.shared_exam_groups:
        members = tuple(rid for rid in group.requirement_ids if rid in gm.allowed and rid not in fixed)
        for rid in members:
            members_of[rid] = members

    load: dict[int, list] = {}
    for rid in gm.allowed:
        if rid in fixed:
            continue
        parts = ctx.exam_vars[rid].parts
        members = members_of.get(rid, (rid,))
        if len(members) > 1:
            first_part = {m: ctx.exam_vars[m].parts[1].student_count for m in members}
            if rid != max(members, key=lambda m: (first_part[m], -m)):
                continue  # the largest member stands for the unit
        for p, part in parts.items():
            students = sum(first_part.values()) if len(members) > 1 else part.student_count
            if students <= SHARED_VENUE_LIMIT:
                continue
            for s in part.starts:
                covered = part.covered_slots[s]
                need = _venues_needed(
                    students, [venues[v].exam_capacity for v in gm.allowed[rid] if _is_free(venues[v], covered)]
                )
                if need is None:
                    continue  # already closed by the capacity check
                for t in covered:
                    load.setdefault(t, []).append(need * gm.x[rid, p, s])

    for t, terms in load.items():
        d = ctx.day_index[t]
        free = [v for v in venues if _is_free(venues[v], [t])]
        reserved = gp.quicksum(gm.reserved_day[v, d] for v in free if (v, d) in gm.reserved_day)
        model.addConstr(gp.quicksum(terms) <= len(free) - reserved)


# ---------- Stage 2: sessions ----------


def start_venue_state(gm: GurobiModel) -> VenueState:
    """The stage-2 state after stage 1: reserved fixed venues per day, every group still to be seated."""
    ctx = gm.ctx
    state = VenueState()
    for (v, d), reserved in gm.reserved_day.items():
        if reserved.X > 0.5:
            state.reserved.setdefault(d, set()).add(v)
    for exam in ctx.data.exams:
        if exam.requirement_id in gm.allowed:
            state.parts_left[exam.requirement_id] = len(ctx.exam_vars[exam.requirement_id].parts)
            for group in exam.groups:
                state.group_left[exam.requirement_id, group.group_id] = group.student_count
                state.group_parts.setdefault(group.group_id, set()).update(
                    (exam.requirement_id, p) for p in ctx.exam_vars[exam.requirement_id].parts
                )
    return state


def session_groups(gm: GurobiModel) -> list[tuple[list[tuple[int, int]], bool]]:
    """Parts per session, in solving order: by day; on each day the sessions with a fixed-venue exam
    first, then the others, each in time order. The flag says a later session of that day still has a
    fixed-venue exam (untyped exams then keep off every reserved venue of the day)."""
    ctx = gm.ctx
    fixed = _fixed_ids(ctx)
    by_session: dict[int, list[tuple[int, int]]] = {}
    for (rid, p), s in sorted(gm.fixed_start.items()):
        if rid in gm.allowed:
            by_session.setdefault(ctx.session_of[s], []).append((rid, p))
    has_owner = {k for k, parts in by_session.items() if any(rid in fixed for rid, _ in parts)}
    day_of = {k: ctx.day_index[ctx.sessions[k][0].timeslot_id] for k in by_session}
    order = sorted(by_session, key=lambda k: (day_of[k], k not in has_owner, k))
    groups = []
    for index, k in enumerate(order):
        pending = any(day_of[later] == day_of[k] and later in has_owner for later in order[index + 1:])
        groups.append((by_session[k], pending))
    return groups


def build_session_venue_model(
        gm: GurobiModel,
        env: gp.Env,
        parts: list[tuple[int, int]],
        state: VenueState,
        owners_pending: bool = False,
        weights: StageTwoWeights = STAGE_TWO_WEIGHTS,
) -> SessionVenueModel:
    """The venue model of one session: seating, capacity per venue and slot, V-4, and the soft rules
    R1..R7 as one weighted objective."""
    ctx = gm.ctx
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    exams = {exam.requirement_id: exam for exam in ctx.data.exams}
    fixed = _fixed_ids(ctx)
    sm = SessionVenueModel(model=gp.Model(env=env), parts=parts)
    model = sm.model
    model.Params.Seed = 0
    day = ctx.day_index[gm.fixed_start[parts[0]]]
    reserved = state.reserved.get(day, set())
    # V-4: untyped exams keep off the fixed venues fixed-venue exams use today (all reserved ones while
    # a later session of the day still has a fixed-venue exam).
    blocked = state.used_by_owners.get(day, set()) | (reserved if owners_pending else set())

    # ----- variables and seating -----
    in_slot: dict[tuple[int, int], list] = {}
    for rid, p in parts:
        part = ctx.exam_vars[rid].parts[p]
        covered = part.covered_slots[gm.fixed_start[rid, p]]
        allowed = [v for v in gm.allowed[rid] if _is_free(venues[v], covered)]
        if rid in fixed:
            allowed = [v for v in allowed if v in reserved]
        else:
            allowed = [v for v in allowed if v not in blocked]
        sm.allowed[rid, p] = allowed
        for v in allowed:
            limit = min(venues[v].exam_capacity, part.student_count)
            name = f"{rid}_{p}_{v}"
            use = sm.use[rid, p, v] = model.addVar(vtype=GRB.BINARY, name=f"use_{name}")
            alloc = sm.alloc[rid, p, v] = model.addVar(vtype=GRB.INTEGER, ub=limit, name=f"alloc_{name}")
            for group in exams[rid].groups:
                sm.group_alloc[rid, p, group.group_id, v] = model.addVar(
                    vtype=GRB.INTEGER, ub=min(venues[v].exam_capacity, state.group_left[rid, group.group_id]),
                    name=f"galloc_{name}_{group.group_id}",
                )
            # A venue is used exactly when it gets students.
            model.addConstr(alloc <= limit * use)
            model.addConstr(alloc >= min(1, part.student_count) * use)
            model.addConstr(
                gp.quicksum(sm.group_alloc[rid, p, g.group_id, v] for g in exams[rid].groups) == alloc
            )
            for t in covered:
                in_slot.setdefault((v, t), []).append(alloc)
        model.addConstr(gp.quicksum(sm.alloc[rid, p, v] for v in allowed) == part.student_count)

    # Groups may split over venues and over the two parts of a split exam.
    for rid in {rid for rid, _ in parts}:
        mine = [p for other, p in parts if other == rid]
        last = len(mine) == state.parts_left[rid]
        for group in exams[rid].groups:
            seated = gp.quicksum(
                sm.group_alloc[rid, p, group.group_id, v] for p in mine for v in sm.allowed[rid, p]
            )
            left = state.group_left[rid, group.group_id]
            model.addConstr(seated == left if last else seated <= left)

    # Capacity of every venue in every slot.
    for (v, _), allocs in in_slot.items():
        if len(allocs) > 1:
            model.addConstr(gp.quicksum(allocs) <= venues[v].exam_capacity)

    # V-4 inside the session: a fixed venue a fixed-venue exam uses is not used by untyped exams.
    owner_uses = [(key, use) for key, use in sm.use.items() if key[0] in fixed]
    for (rid, p, v), use in sm.use.items():
        if rid in fixed:
            continue
        for (_, _, owner_v), owner_use in owner_uses:
            if owner_v == v:
                model.addConstr(use + owner_use <= 1)

    model.setObjective(_soft_rules(gm, sm, state, weights), GRB.MINIMIZE)
    return sm


def _soft_rules(gm: GurobiModel, sm: SessionVenueModel, state: VenueState, weights: StageTwoWeights) -> gp.LinExpr:
    """R1..R7 of one session as a weighted sum (see the module docstring)."""
    ctx, model = gm.ctx, sm.model
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    students = {(rid, p): ctx.exam_vars[rid].parts[p].student_count for rid, p in sm.parts}
    terms = []

    # R1/R2: priority steps per seated student, so a big exam in a worse venue costs more.
    for (rid, p, v), alloc in sm.alloc.items():
        steps = venue_priority(venues[v]) - 1
        if steps:
            terms.append(weights.priority * steps * alloc)

    # R3: a venue open in the session costs its whole capacity (the students are fixed: empty seats).
    uses_of: dict[int, list] = {}
    for (rid, p, v), use in sm.use.items():
        uses_of.setdefault(v, []).append(((rid, p), use))
    opened: dict[int, gp.Var] = {}
    for v, uses in uses_of.items():
        is_open = opened[v] = model.addVar(vtype=GRB.BINARY, name=f"open_{v}")
        for _, use in uses:
            model.addConstr(is_open >= use)
        terms.append(weights.seat * venues[v].exam_capacity * is_open)
        # P3: a reserve venue is opened only when the others cannot seat the session.
        if venue_priority(venues[v]) >= RESERVE_PRIORITY:
            terms.append(weights.reserve * is_open)

    # P1: a main venue is not left empty while a worse venue is open (idle_ = 1 when it is).
    main = [v for v in opened if venue_priority(venues[v]) <= MAIN_PRIORITY]
    worse_venues = [v for v in opened if v not in main]
    for v in main:
        idle_ = model.addVar(lb=0, name=f"idle_{v}")
        for other in worse_venues:
            model.addConstr(idle_ >= opened[other] - opened[v])
        terms.append(weights.main_idle * idle_)

    # R4: at most one venue of an exam part is not full (full = all the students the venue can take).
    full: dict[tuple[int, int, int], gp.Var] = {}
    for key in sm.parts:
        allowed = sm.allowed[key]
        if len(allowed) < 2:
            continue
        rid, p = key
        for v in allowed:
            limit = min(venues[v].exam_capacity, students[key])
            full_ = full[rid, p, v] = model.addVar(vtype=GRB.BINARY, name=f"full_{rid}_{p}_{v}")
            model.addConstr(sm.alloc[rid, p, v] >= limit * full_)
        partial_ = model.addVar(lb=0, name=f"partial_{rid}_{p}")
        model.addConstr(partial_ >= gp.quicksum(sm.use[rid, p, v] for v in allowed)
                        - gp.quicksum(full[rid, p, v] for v in allowed) - 1)
        terms.append(weights.partial * partial_)

        # B: a used better venue is full whenever a worse venue is used too.
        ranked = sorted(allowed, key=lambda v: fill_order_key(venues[v]))
        for i, better in enumerate(ranked):
            for worse in ranked[i + 1:]:
                order_break_ = model.addVar(lb=0, name=f"order_break_{rid}_{p}_{better}_{worse}")
                model.addConstr(order_break_ >= sm.use[rid, p, better] + sm.use[rid, p, worse] - 1
                                - full[rid, p, better])
                terms.append(weights.fill_order * order_break_)

    # A: two big parts of different shared groups (an exam without one is its own group) in one venue.
    group_of = {rid: ("exam", rid) for rid, _ in sm.parts}
    for index, shared in enumerate(ctx.data.shared_exam_groups):
        for rid in shared.requirement_ids:
            if rid in group_of:
                group_of[rid] = ("shared", index)
    big = [key for key in sm.parts if students[key] > SHARED_VENUE_LIMIT]
    for i, first in enumerate(big):
        for second in big[i + 1:]:
            if group_of[first[0]] == group_of[second[0]]:
                continue
            for v in set(sm.allowed[first]) & set(sm.allowed[second]):
                conflict_ = model.addVar(lb=0, name=f"conflict_{first[0]}_{first[1]}_{second[0]}_{second[1]}_{v}")
                model.addConstr(conflict_ >= sm.use[(*first, v)] + sm.use[(*second, v)] - 1)
                terms.append(weights.big_mix * conflict_)

    # R5: smaller members of a shared exam group use only venues of the largest member.
    for shared in ctx.data.shared_exam_groups:
        members = [key for key in sm.parts if key[0] in shared.requirement_ids]
        if len(members) < 2:
            continue
        largest = max(members, key=lambda key: (students[key], -key[0]))
        for rid, p in members:
            if (rid, p) == largest:
                continue
            for v in sm.allowed[rid, p]:
                sep_ = model.addVar(lb=0, name=f"sep_{rid}_{p}_{v}")
                model.addConstr(sep_ >= sm.use[rid, p, v] - sm.use.get((*largest, v), 0))
                terms.append(weights.shared * sep_)

    # R6: a small exam part alone in a venue (no other part of the session there).
    for v, uses in uses_of.items():
        for key, use in uses:
            if students[key] > SHARED_VENUE_LIMIT:
                continue  # a big part is R6b
            others = [other_use for other, other_use in uses if other != key]
            alone_ = model.addVar(lb=0, name=f"alone_{key[0]}_{key[1]}_{v}")
            model.addConstr(alone_ >= use - gp.quicksum(others))
            terms.append(weights.alone * alone_)

    # R6b: a small piece of a big part alone in a venue (small_piece_ = 1 when it seats <= SHARED_VENUE_LIMIT).
    for v, uses in uses_of.items():
        for key, use in uses:
            if students[key] <= SHARED_VENUE_LIMIT:
                continue  # a small part is R6
            others = [other_use for other, other_use in uses if other != key]
            small_piece_ = model.addVar(vtype=GRB.BINARY, name=f"small_piece_{key[0]}_{key[1]}_{v}")
            model.addConstr(sm.alloc[(*key, v)] >= (SHARED_VENUE_LIMIT + 1) * (use - small_piece_))
            alone_ = model.addVar(lb=0, name=f"alone_piece_{key[0]}_{key[1]}_{v}")
            model.addConstr(alone_ >= use + small_piece_ - 1 - gp.quicksum(others))
            terms.append(weights.alone * alone_)

    # R4 split and R7 batch venues.
    by_group_part: dict[tuple[int, int, int], list] = {}
    new_venue: dict[tuple[int, int], gp.Var] = {}
    lost_later: dict[tuple[int, int], gp.Var] = {}
    for (rid, p, g, v), group_alloc in sm.group_alloc.items():
        present = model.addVar(vtype=GRB.BINARY, name=f"group_here_{rid}_{p}_{g}_{v}")
        model.addConstr(group_alloc <= min(venues[v].exam_capacity, state.group_left[rid, g]) * present)
        by_group_part.setdefault((rid, p, g), []).append(present)
        # R7: a venue the batch has not used in an earlier session.
        if v not in state.group_history.get(g, set()):
            if (g, v) not in new_venue:
                new_venue[g, v] = model.addVar(vtype=GRB.BINARY, name=f"group_venue_{g}_{v}")
            model.addConstr(new_venue[g, v] >= present)
        # R7 look-ahead: a venue the batch cannot use in one of its later sessions means one more venue later.
        later = state.group_parts.get(g, set()) - set(sm.parts)
        if any(not _usable(gm, venues[v], other) for other in later):
            if (g, v) not in lost_later:
                lost_later[g, v] = model.addVar(vtype=GRB.BINARY, name=f"group_loses_{g}_{v}")
            model.addConstr(lost_later[g, v] >= present)

    # R4 split: a student group spread over several venues (the first venue is free).
    for present in by_group_part.values():
        terms.append(weights.split * (gp.quicksum(present) - 1))
    # R7: every new venue of a batch costs (a batch's first venue only adds a constant).
    terms.extend(weights.batch * used for used in new_venue.values())
    terms.extend(weights.batch * lost for lost in lost_later.values())
    return gp.quicksum(terms)


def record_session(gm: GurobiModel, sm: SessionVenueModel, state: VenueState) -> None:
    """Stores what a solved session decided: seated groups, group venues (VS-5), owners' venues (V-4)."""
    fixed = _fixed_ids(gm.ctx)
    day = gm.ctx.day_index[gm.fixed_start[sm.parts[0]]]
    for (rid, _, g, v), group_alloc in sm.group_alloc.items():
        count = round(group_alloc.X)
        if count > 0:
            state.group_left[rid, g] -= count
            state.group_history.setdefault(g, set()).add(v)
    for (rid, _, v), use in sm.use.items():
        if rid in fixed and use.X > 0.5:
            state.used_by_owners.setdefault(day, set()).add(v)
    for rid, p in sm.parts:
        state.parts_left[rid] -= 1
    for group_parts in state.group_parts.values():
        group_parts.difference_update(sm.parts)


# ---------- Solution ----------


def extract_venue_allocations(
        ctx: SolverContext, sm: SessionVenueModel, requirement_id: int, part: int,
) -> list[VenueAllocation]:
    """Venues with students for one exam part, with their groups, in the output schema format, in fill order
    (the full venues first, the leftover venue last)."""
    exam = next(e for e in ctx.data.exams if e.requirement_id == requirement_id)
    venues = {venue.venue_id: venue for venue in ctx.data.venues}
    result = []
    for v in sorted(sm.allowed[requirement_id, part], key=lambda v: fill_order_key(venues[v])):
        count = round(sm.alloc[requirement_id, part, v].X)
        if count == 0:
            continue
        groups = [
            GroupAllocation(group_id=group.group_id, allocated_count=allocated)
            for group in exam.groups
            if (allocated := round(sm.group_alloc[requirement_id, part, group.group_id, v].X)) > 0
        ]
        result.append(VenueAllocation(venue_id=v, allocated_count=count, groups=groups))
    return result
