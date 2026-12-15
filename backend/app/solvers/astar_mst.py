"""Track 5 (Seif Ahmed Ahmed): Exact A* Search with Admissible Prim's MST Heuristic (Lecture 3).

TODO: Implement `solve_astar_mst`.

Design Checklist:
1. Validate inputs with `n = validate_solver_inputs(matrix, start_index)` and enforce `n <= max_cities` (default 12).
2. Represent each search state as `(current_city, visited_bitmask)` with exact committed path cost `g(n)`.
3. Admissible heuristic `h_MST(current, unvisited)`:
   - If `unvisited` is empty: return exact closing edge `matrix[current][start_index]`.
   - Otherwise: compute Prim's Minimum Spanning Tree weight over `unvisited`, plus:
     (a) shortest edge from `current` to any city in `unvisited`, AND
     (b) shortest edge from `start_index` to any city in `unvisited`.
   - Because any valid completion of the tour forms a spanning path through `unvisited` connected to both `current` and `start_index`, `h_MST(n)` NEVER overestimates true remaining cost (`f(n) = g(n) + h_MST(n) <= OPT`).
   - Cache MST weights by `unvisited_bitmask` for huge speedups!
4. Run best-first A* priority queue (`heapq`) keyed on `(f, g, ...)`:
   - Track `nodes_expanded` (`evaluations`) and `peak_frontier` (max heap size).
   - Reconstruct full tour order once the goal state `(start_index, full_mask)` is popped!
5. Return `SolverResult(algorithm="astar_mst", order=..., distance_km=..., runtime_ms=..., convergence=..., evaluations=nodes_expanded, peak_frontier=peak_frontier)`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.distance import evaluate_tour_km  # noqa: F401
from app.solvers.base import (  # noqa: F401
    ConvergencePoint,
    SolverResult,
    validate_solver_inputs,
)


def solve_astar_mst(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    max_cities: int = 12,
    seed: int | None = None,
) -> SolverResult:
    """Find the provably optimal closed TSP tour via A* with an admissible Prim's MST lower bound."""
    n = validate_solver_inputs(matrix, start_index)
    if n > max_cities:
        raise ValueError(f"A* MST exact solver supports at most {max_cities} cities (got {n})")
    raise NotImplementedError(
        "TODO (Track 5 - Seif Ahmed Ahmed): Implement solve_astar_mst() in "
        "backend/app/solvers/astar_mst.py"
    )
