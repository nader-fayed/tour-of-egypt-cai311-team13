"""Track 3 (Mariam Hussien): Simulated Annealing (Metropolis) TSP Solver.

TODO: Implement `solve_simulated_annealing`.

Design Checklist:
1. Validate inputs with `n = validate_solver_inputs(matrix, start_index)` and create `rng = random.Random(seed)`.
2. Start from a random valid permutation anchored at `start_index`.
3. Compute adaptive initial temperature `T` when `initial_temp is None` (e.g., scaled to initial tour / average edge length).
4. Loop for `step in range(steps)`:
   - Sample a random 2-opt reversal slice `1 <= i < j < n`.
   - Compute exact O(1) cost change `delta = two_opt_delta(current, i, j, matrix)`.
   - Accept if `delta < 0` OR `rng.random() < math.exp(-delta / max(T, 1e-12))` (Metropolis rule).
   - Track global best tour whenever `current_km < best_km`.
   - Cool temperature geometrically: `T *= cooling_rate` (default `0.995`).
5. Apply a final `two_opt_polish(best, matrix)` to remove any residual crossings.
6. Return `SolverResult(algorithm="simulated_annealing", order=..., distance_km=..., runtime_ms=..., convergence=..., evaluations=..., snapshots=...)`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.distance import evaluate_tour_km  # noqa: F401
from app.solvers.base import (  # noqa: F401
    ConvergencePoint,
    SolverResult,
    TourSnapshot,
    downsample_snapshots,
    two_opt_delta,
    two_opt_polish,
    validate_solver_inputs,
)


def solve_simulated_annealing(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    initial_temp: float | None = None,
    cooling_rate: float = 0.995,
    steps: int = 4500,
) -> SolverResult:
    """Solve TSP via Simulated Annealing with 2-opt proposals and geometric cooling."""
    validate_solver_inputs(matrix, start_index)
    raise NotImplementedError(
        "TODO (Track 3 - Mariam Hussien): Implement solve_simulated_annealing() in "
        "backend/app/solvers/simulated_annealing.py"
    )
