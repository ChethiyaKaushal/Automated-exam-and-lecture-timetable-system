"""Gurobi MIP version of the exam timetable solver (the only package that imports gurobipy)."""

from app.solver_gurobi.solve import solve_gurobi

__all__ = ["solve_gurobi"]
