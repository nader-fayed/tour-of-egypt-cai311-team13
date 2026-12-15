"""Track 4 (Abdullah / @zbeider): Greedy Nearest Neighbor TSP Solver.

TODO: Implement `solve_nearest_neighbor`.

Design Checklist:
1. Validate inputs with `n = validate_solver_inputs(matrix, start_index)`.
2. Start `order = [start_index]` and track `unvisited = [i for i in range(n) if i != start_index]`.
3. Repeat until `unvisited` is empty:
   - Rank remaining unvisited cities by distance `matrix[current][cand]`.
   - Normally pick the closest unvisited city (deterministic O(N^2) greedy).
   - If `jitter_prob > 0.0` and `len(unvisited) > 1` and `rng.random() < jitter_prob`,
     pick the 2nd-closest city instead (creates diverse warm-start tours for batches!).
   - Append chosen city to `order`, remove from `unvisited`, and record partial progress in `convergence`.
4. Evaluate exact closed-loop length via `evaluate_tour_km(order, matrix)`.
5. Return `SolverResult(algorithm="nearest_neighbor", order=order, distance_km=..., runtime_ms=..., convergence=..., evaluations=..., snapshots=...)`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.distance import evaluate_tour_km  # noqa: F401
from app.solvers.base import (  # noqa: F401
    ConvergencePoint,
    SolverResult,
    TourSnapshot,
    validate_solver_inputs,
)


def solve_nearest_neighbor(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    jitter_prob: float = 0.0,
) -> SolverResult:
    """Construct a closed TSP tour greedily by stepping to the closest unvisited city."""
    validate_solver_inputs(matrix, start_index)
    raise NotImplementedError(
        "TODO (Track 4 - Abdullah): Implement solve_nearest_neighbor() in "
        "backend/app/solvers/nearest_neighbor.py"
    )
