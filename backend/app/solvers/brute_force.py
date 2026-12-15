"""Track 5 (Seif Ahmed Ahmed): Exact Symmetry-Pruned Brute Force TSP Oracle.

TODO: Implement `solve_brute_force`.

Design Checklist:
1. Validate inputs with `n = validate_solver_inputs(matrix, start_index)`.
2. Enforce the combinatorial guard: if `n > BRUTE_FORCE_MAX_CITIES` (10), raise `ValueError(...)`.
3. Anchor city 0 at `start_index` (eliminates N cyclic rotations).
4. Iterate over `itertools.permutations(others)` where `others = [i for i in range(n) if i != start_index]`:
   - Enforce canonical reversal symmetry: skip whenever `perm[0] > perm[-1]` (cuts search in half -> exactly (N-1)!/2 unique cycles!).
   - Compute closed tour distance and keep the shortest `best_order` and `best_km`.
5. Track `cycles_evaluated` (must equal `(n - 1)! // 2`, e.g., 181,440 at N=10!).
6. Return `SolverResult(algorithm="brute_force", order=best_order, distance_km=best_km, runtime_ms=..., convergence=..., evaluations=cycles_evaluated, cycles_evaluated=cycles_evaluated)`.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.distance import evaluate_tour_km  # noqa: F401
from app.solvers.base import (  # noqa: F401
    ConvergencePoint,
    SolverResult,
    validate_solver_inputs,
)

BRUTE_FORCE_MAX_CITIES = 10
MAX_BRUTE_FORCE_CITIES = BRUTE_FORCE_MAX_CITIES


def solve_brute_force(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
) -> SolverResult:
    """Find the provably optimal closed tour via canonical symmetry-pruned enumeration."""
    n = validate_solver_inputs(matrix, start_index)
    if n > BRUTE_FORCE_MAX_CITIES:
        raise ValueError(
            f"Brute force exact solver supports at most {BRUTE_FORCE_MAX_CITIES} cities (got {n})"
        )
    raise NotImplementedError(
        "TODO (Track 5 - Seif Ahmed Ahmed): Implement solve_brute_force() in "
        "backend/app/solvers/brute_force.py"
    )
