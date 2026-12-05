r"""Compare CP-SAT, Gurobi (hierarchical) and Gurobi (weighted) on the same input and time limit.

Usage (from ai-service/):
    .venv\Scripts\python.exe scripts\benchmark_solvers.py <input.json> <time_limit>
<input.json> may be a SolverInput or {"input": SolverInput, ...}. The runs are one after the other.
Every metric is computed from the SolverOutput and the input with the same code for all runs.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas import SolverInput, SolverOutput  # noqa: E402
from app.solver import build_context, solve  # noqa: E402
from app.solver_gurobi import solve_gurobi  # noqa: E402


def metrics(data: SolverInput, output: SolverOutput, wall: float) -> dict[str, str]:
    """One column of the table."""
    ctx = build_context(data)
    dates = {a.requirement_id: a.date for a in output.assignments if a.part == 1}
    split = {a.requirement_id for a in output.assignments if a.part == 2}

    def pairs(kind: str, days_apart: int, skip_split: bool) -> int:
        return sum(
            1 for p in data.conflict_pairs
            if p.conflict_type.value == kind
            and p.first_requirement_id in dates and p.second_requirement_id in dates
            and not (skip_split and {p.first_requirement_id, p.second_requirement_id} & split)
            and abs((dates[p.first_requirement_id] - dates[p.second_requirement_id]).days) == days_apart
        )

    sessions: dict[int, int] = {}
    days = {d: 0 for d in set(ctx.day_index.values())}
    for a in output.assignments:
        session = ctx.session_of[a.start_timeslot_id]
        sessions[session] = sessions.get(session, 0) + a.student_count
        days[ctx.day_index[a.start_timeslot_id]] += a.student_count
    venue_counts = [len(a.venues) for a in output.assignments]
    small = sum(1 for a in output.assignments for v in a.venues if v.allocated_count < 10)
    stats = output.stats
    objective = "-" if stats.objective_value is None else f"{stats.objective_value:,.0f}"
    bound = "-" if stats.best_bound is None else f"{stats.best_bound:,.0f}"
    return {
        "status": output.status.value,
        "solve time (s)": f"{stats.solve_time_seconds:.1f}",
        "wall time incl. build (s)": f"{wall:.1f}",
        "objective / bound": f"{objective} / {bound}",
        "scheduled / unscheduled": f"{len(dates)} / {len(output.unscheduled)}",
        "S-a adjacent proper pairs": str(pairs("DIFFERENT_DAY", 1, skip_split=False)),
        "S-d same-day repeat pairs": str(pairs("NO_TIME_OVERLAP", 0, skip_split=True)),
        "busiest session (students)": str(max(sessions.values(), default=0)),
        "quietest / busiest day": f"{min(days.values())} / {max(days.values())}",
        "venues per exam avg / max": (
            f"{sum(venue_counts) / len(venue_counts):.2f} / {max(venue_counts)}" if venue_counts else "-"
        ),
        "allocations under 10 seats": str(small),
    }


def main() -> None:
    path, limit = sys.argv[1], float(sys.argv[2])
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    data = SolverInput.model_validate(raw.get("input", raw))
    runs = {
        "CP-SAT": lambda: solve(data, limit),
        "Gurobi hier.": lambda: solve_gurobi(data, limit),
        "Gurobi weighted": lambda: solve_gurobi(data, limit, weighted=True),
    }
    columns = {}
    for name, run in runs.items():
        started = time.monotonic()
        output = run()
        columns[name] = metrics(data, output, time.monotonic() - started)
        print(f"{name} done: {columns[name]['status']}", file=sys.stderr)

    print(f"{len(data.exams)} exams, {len(data.conflict_pairs)} pairs, "
          f"{len({s.date for s in data.timeslots})} dates, {len(data.venues)} venues, time limit {limit:g} s")
    print("Objective: CP-SAT and Gurobi weighted = weighted sum; Gurobi hier. = S-a count.")
    rows = list(next(iter(columns.values())))
    width = max(len(row) for row in rows)
    cell = max(18, max(len(v) for c in columns.values() for v in c.values()))
    print(f"{'':{width}}  " + "  ".join(f"{name:>{cell}}" for name in columns))
    for row in rows:
        print(f"{row:{width}}  " + "  ".join(f"{columns[name][row]:>{cell}}" for name in columns))


if __name__ == "__main__":
    main()
