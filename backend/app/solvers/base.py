"""Shared solver contracts, input checks, and 2-opt local search helpers.

Every TSP solver in this package returns a SolverResult built from the same
route representation: a list of city indices starting at start_index, visiting
each remaining city once, and closing back to start_index implicitly.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.distance import evaluate_tour_km

MIN_SOLVER_CITIES = 3


@dataclass(frozen=True, slots=True)
class ConvergencePoint:
    """Single checkpoint along an optimization run's best-distance trajectory."""

    step: int
    distance_km: float
    progress_pct: float = 0.0

    @property
    def best_km(self) -> float:
        """Alias for distance_km."""
        return self.distance_km


@dataclass(frozen=True, slots=True)
class TourSnapshot:
    """Intermediate tour state captured for live step-by-step map playback."""

    step: int
    distance_km: float
    order: list[int]
    note: str = ""


@dataclass(frozen=True, slots=True)
class SolverResult:
    """Standardized output returned by every TSP solver."""

    algorithm: str
    order: list[int]
    distance_km: float
    runtime_ms: float
    convergence: list[ConvergencePoint]
    evaluations: int = 0
    cycles_evaluated: int = 0
    peak_frontier: int = 0
    snapshots: list[TourSnapshot] = field(default_factory=list)

    @property
    def execution_time_ms(self) -> float:
        """Alias for runtime_ms."""
        return self.runtime_ms


def validate_solver_inputs(matrix: Sequence[Sequence[float]], start_index: int) -> int:
    """Check that matrix is square with at least 3 cities and a valid start_index.

    A closed cycle needs at least 3 cities; fewer than 3 has only one possible
    undirected loop. Checking matrix dimensions up front keeps inner solver
    loops free of bounds checks.
    """
    n = len(matrix)
    if n < MIN_SOLVER_CITIES:
        raise ValueError(f"TSP requires at least {MIN_SOLVER_CITIES} cities, got {n}")
    if any(len(row) != n for row in matrix):
        raise ValueError("Distance matrix must be square (N x N)")
    if not (0 <= start_index < n):
        raise ValueError(f"start_index {start_index} out of bounds for {n} cities")
    return n


def two_opt_delta(
    order: Sequence[int],
    i: int,
    j: int,
    matrix: Sequence[Sequence[float]],
) -> float:
    """Compute the O(1) tour length change from reversing order[i : j + 1].

    Reversing the slice order[i : j + 1] replaces two edges in the cycle:
    (a, b) and (c, d) become (a, c) and (b, d), where a = order[i - 1],
    b = order[i], c = order[j], and d = order[(j + 1) % n]. Because Haversine
    distances are symmetric, the reversed inner segment has the same length
    backward as forward, so only those four edge lookups affect the total.

    Requires 1 <= i < j <= len(order) - 1 so index 0 (the home city) never moves.
    """
    n = len(order)
    # Reversing order[1 : n] flips the direction of the entire cycle without
    # changing any edges, so the length delta is always zero.
    if i == 1 and j == n - 1:
        return 0.0
    a = order[i - 1]
    b = order[i]
    c = order[j]
    d = order[(j + 1) % n]
    return (matrix[a][c] + matrix[b][d]) - (matrix[a][b] + matrix[c][d])


def two_opt_polish(
    order: Sequence[int],
    matrix: Sequence[Sequence[float]],
    max_evaluations: int | None = None,
    on_step: Callable[[float], None] | None = None,
    on_route: Callable[[list[int], float], None] | None = None,
) -> tuple[list[int], int]:
    """Run steepest-descent 2-opt until no improving swap exists or cap is hit.

    In each pass, this scans every valid cut pair (i, j) with index 0 anchored,
    tracks the single swap with the most negative delta, and applies it. Passes
    repeat until the tour reaches a 2-opt local minimum. Returns the polished
    route and the count of candidate swaps evaluated.
    """
    route = list(order)
    n = len(route)
    evaluations = 0
    current_km = (
        evaluate_tour_km(route, matrix) if (on_step is not None or on_route is not None) else 0.0
    )
    improved = True

    while improved:
        improved = False
        # Require at least -1e-9 improvement so floating-point rounding never
        # triggers an endless loop of zero-gain swaps.
        best_delta = -1e-9
        best_i = -1
        best_j = -1

        for i in range(1, n - 1):
            a = route[i - 1]
            b = route[i]
            # Cache rows and edge (a, b) outside the inner j loop to avoid
            # repeated list indexing over O(N^2) pairs per pass.
            row_a = matrix[a]
            row_b = matrix[b]
            ab = row_a[b]
            for j in range(i + 1, n):
                if i == 1 and j == n - 1:
                    continue
                if max_evaluations is not None and evaluations >= max_evaluations:
                    # Apply the best swap found earlier in this partial pass
                    # before returning so evaluation budgets stay strict.
                    if best_i != -1:
                        route[best_i : best_j + 1] = reversed(route[best_i : best_j + 1])
                        if on_step is not None or on_route is not None:
                            current_km += best_delta
                            if on_step is not None:
                                on_step(current_km)
                            if on_route is not None:
                                on_route(list(route), current_km)
                    return route, evaluations
                evaluations += 1
                c = route[j]
                d = route[0] if j + 1 == n else route[j + 1]
                delta = (row_a[c] + row_b[d]) - (ab + matrix[c][d])
                if delta < best_delta:
                    best_delta = delta
                    best_i = i
                    best_j = j

        if best_i != -1:
            route[best_i : best_j + 1] = reversed(route[best_i : best_j + 1])
            improved = True
            if on_step is not None or on_route is not None:
                current_km += best_delta
                if on_step is not None:
                    on_step(current_km)
                if on_route is not None:
                    on_route(list(route), current_km)

    return route, evaluations


def downsample_snapshots(
    snapshots: Sequence[TourSnapshot],
    max_frames: int = 24,
) -> list[TourSnapshot]:
    """Keep at most max_frames snapshots while preserving the start and final frame."""
    total = len(snapshots)
    if total <= max_frames:
        return list(snapshots)
    indices = {0, total - 1}
    step = (total - 1) / (max_frames - 1)
    for k in range(1, max_frames - 1):
        indices.add(round(k * step))
    return [snapshots[idx] for idx in sorted(indices)]


def downsample_convergence(
    points: Sequence[ConvergencePoint],
    max_points: int = 40,
) -> list[ConvergencePoint]:
    """Reduce long convergence traces to at most max_points evenly spaced entries.

    Always keeps index 0 (initial state) and index total - 1 (final result) so
    charts display both the starting tour cost and exact ending cost.
    """
    total = len(points)
    if total <= max_points:
        return list(points)
    indices = {0, total - 1}
    step = (total - 1) / (max_points - 1)
    for k in range(1, max_points - 1):
        indices.add(round(k * step))
    return [points[idx] for idx in sorted(indices)]
