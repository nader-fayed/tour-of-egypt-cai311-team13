"""Pure-Python Traveling Salesperson Problem solvers for Tour of Egypt.

Re-exports shared solver result dataclasses and 2-opt local refinement helpers.
Individual solver functions live in sibling modules (nearest_neighbor,
hill_climbing, simulated_annealing, local_beam, genetic_algorithm,
brute_force, astar_mst, random_sampler).
"""

from app.solvers.base import (
    ConvergencePoint,
    SolverResult,
    TourSnapshot,
    downsample_snapshots,
    two_opt_delta,
    two_opt_polish,
)

__all__ = [
    "ConvergencePoint",
    "SolverResult",
    "TourSnapshot",
    "downsample_snapshots",
    "two_opt_delta",
    "two_opt_polish",
]
