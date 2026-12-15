"""Random-restart 2-opt Hill Climbing TSP solver.

Single-start hill climbing stops as soon as no single 2-opt edge swap shrinks
the tour, leaving it trapped in whatever local minimum sits near its starting
permutation. Launching multiple shuffled restarts explores separate basins of
attraction under a shared swap-evaluation cap.
"""

import random
import time
from collections.abc import Sequence

from app.distance import evaluate_tour_km
from app.solvers.base import (
    ConvergencePoint,
    SolverResult,
    TourSnapshot,
    downsample_convergence,
    downsample_snapshots,
    two_opt_polish,
    validate_solver_inputs,
)


def solve_hill_climbing_2opt(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    restarts: int = 8,
    max_evaluations: int = 25000,
) -> SolverResult:
    """Run multi-start steepest-descent 2-opt Hill Climbing anchored at start_index.

    Each restart builds a random valid permutation, descends to its 2-opt local
    minimum using two_opt_polish, and updates the global incumbent if the new
    valley improves on earlier restarts.
    """
    n = validate_solver_inputs(matrix, start_index)
    if restarts < 1:
        raise ValueError(f"restarts must be >= 1, got {restarts}")

    t0 = time.perf_counter()
    rng = random.Random(seed)
    others = [i for i in range(n) if i != start_index]

    best_order: list[int] | None = None
    best_km = float("inf")
    evaluations = 0
    raw_trace: list[float] = []
    snapshots: list[TourSnapshot] = []
    snap_step = 0

    def record_step(step_km: float) -> None:
        # Track running global incumbent rather than an individual restart's uphill jump.
        raw_trace.append(min(best_km, step_km))

    def record_route(route_now: list[int], step_km: float) -> None:
        nonlocal snap_step
        if step_km < best_km - 1e-6 or not snapshots:
            snap_step += 1
            snapshots.append(
                TourSnapshot(
                    step=snap_step,
                    distance_km=step_km,
                    order=route_now,
                    note=f"2-Opt uncross move -> {step_km:.1f} km",
                )
            )

    for restart_idx in range(restarts):
        # Stop early once the evaluation budget is spent, as long as at least one
        # complete tour has already been recorded.
        if evaluations >= max_evaluations and best_order is not None:
            break

        # Draw a fresh random closed tour anchored at start_index for this restart.
        perm = list(others)
        rng.shuffle(perm)
        route = [start_index, *perm]
        initial_km = evaluate_tour_km(route, matrix)
        evaluations += 1

        if initial_km < best_km:
            best_km = initial_km
            best_order = list(route)
            snapshots.append(
                TourSnapshot(
                    step=snap_step,
                    distance_km=initial_km,
                    order=list(route),
                    note=f"Restart #{restart_idx + 1} initial random tour",
                )
            )
        raw_trace.append(best_km)

        # Spend only the remaining budget on steepest-descent 2-opt moves.
        remaining_evals = max(0, max_evaluations - evaluations)
        polished, step_evals = two_opt_polish(
            route,
            matrix,
            max_evaluations=remaining_evals,
            on_step=record_step,
            on_route=record_route if restart_idx == 0 else None,
        )
        evaluations += step_evals
        polished_km = evaluate_tour_km(polished, matrix)
        if polished_km < best_km:
            best_km = polished_km
            best_order = polished
            snap_step += 1
            snapshots.append(
                TourSnapshot(
                    step=snap_step,
                    distance_km=polished_km,
                    order=list(polished),
                    note=f"Restart #{restart_idx + 1} new best valley ({polished_km:.1f} km)",
                )
            )
        raw_trace.append(best_km)

    assert best_order is not None
    final_km = evaluate_tour_km(best_order, matrix)
    raw_trace.append(final_km)
    if not snapshots or snapshots[-1].order != best_order:
        snapshots.append(
            TourSnapshot(
                step=snap_step + 1,
                distance_km=final_km,
                order=list(best_order),
                note="Final multi-start 2-Opt local optimum",
            )
        )

    # Smooth the trace into a monotonically non-increasing curve ending at final_km
    # in case incremental step deltas drifted by floating-point epsilon.
    running_best = raw_trace[0]
    monotone_points: list[ConvergencePoint] = []
    total_pts = len(raw_trace)
    for idx, val in enumerate(raw_trace):
        running_best = min(running_best, val)
        pct = 100.0 if total_pts == 1 else (idx / (total_pts - 1)) * 100.0
        dist = final_km if idx == total_pts - 1 else max(final_km, running_best)
        monotone_points.append(ConvergencePoint(step=idx + 1, distance_km=dist, progress_pct=pct))

    convergence = downsample_convergence(monotone_points, max_points=40)
    compact_snaps = downsample_snapshots(snapshots, max_frames=20)
    runtime_ms = (time.perf_counter() - t0) * 1000.0

    return SolverResult(
        algorithm="hill_climbing",
        order=best_order,
        distance_km=final_km,
        runtime_ms=runtime_ms,
        convergence=convergence,
        evaluations=evaluations,
        snapshots=compact_snaps,
    )


solve_hill_climbing = solve_hill_climbing_2opt
