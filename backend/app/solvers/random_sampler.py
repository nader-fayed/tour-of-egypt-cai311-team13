"""Track 6 (Jannah Refay): Monte Carlo Random Valid Tour Baseline Sampler.

TODO: Implement `generate_random_tours` and `solve_random_tours`.

Design Checklist:
1. Validate inputs with `n = validate_solver_inputs(matrix, start_index)` and `count >= 1`.
2. Create `rng = random.Random(seed)` so repeated calls with the same seed are 100% reproducible.
3. For each of `count` samples:
   - Shuffle `[i for i in range(n) if i != start_index]` and prepend `start_index`.
   - Evaluate closed-loop distance via `evaluate_tour_km(order, matrix)`.
   - Wrap in `SolverResult(algorithm="random", order=order, distance_km=dist, runtime_ms=..., convergence=..., evaluations=1)`.
4. Compute `best`, `worst`, `mean_distance_km`, and `total_runtime_ms` and return `RandomSamplingBatch(...)`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.distance import evaluate_tour_km  # noqa: F401
from app.solvers.base import (  # noqa: F401
    ConvergencePoint,
    SolverResult,
    validate_solver_inputs,
)


@dataclass(frozen=True, slots=True)
class RandomSamplingBatch:
    """Summary of K uniformly sampled valid closed tours anchored at start_index."""

    tours: list[SolverResult]
    best: SolverResult
    worst: SolverResult
    mean_distance_km: float
    total_runtime_ms: float


def generate_random_tours(
    matrix: Sequence[Sequence[float]],
    count: int = 10,
    start_index: int = 0,
    seed: int | None = None,
) -> RandomSamplingBatch:
    """Generate `count` uniformly sampled valid closed tours and summary statistics."""
    validate_solver_inputs(matrix, start_index)
    if count < 1:
        raise ValueError("count must be at least 1")
    raise NotImplementedError(
        "TODO (Track 6 - Jannah Refay): Implement generate_random_tours() in "
        "backend/app/solvers/random_sampler.py"
    )


def solve_random_tours(
    matrix: Sequence[Sequence[float]],
    home_idx: int = 0,
    num_tours: int = 10,
    seed: int | None = None,
) -> list[SolverResult]:
    """Compatibility wrapper returning the list of `SolverResult` tours."""
    return generate_random_tours(
        matrix=matrix, count=num_tours, start_index=home_idx, seed=seed
    ).tours
