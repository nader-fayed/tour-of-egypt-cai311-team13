"""Track 5 (Seif Ahmed Ahmed): exact search by trying each unique round trip."""

from collections.abc import Sequence
from itertools import permutations
from math import factorial
from time import perf_counter

from app.distance import evaluate_tour_km
from app.solvers.base import ConvergencePoint, SolverResult, validate_solver_inputs

BRUTE_FORCE_MAX_CITIES = 10
MAX_BRUTE_FORCE_CITIES = BRUTE_FORCE_MAX_CITIES


def solve_brute_force(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
) -> SolverResult:
    """Keep the home city fixed and check one direction of each tour."""
    n = validate_solver_inputs(matrix, start_index)
    if n > BRUTE_FORCE_MAX_CITIES:
        raise ValueError(
            f"Brute force exact solver supports at most {BRUTE_FORCE_MAX_CITIES} cities (got {n})"
        )

    start_time = perf_counter()
    others = [city for city in range(n) if city != start_index]
    total_cycles = factorial(n - 1) // 2
    cycles = 0
    best_km = float("inf")
    best_order = []
    convergence = []

    for route in permutations(others):
        # A tour and its reverse have the same distance on our symmetric map.
        if route[0] > route[-1]:
            continue

        order = [start_index] + list(route)
        distance = evaluate_tour_km(order, matrix)
        cycles += 1
        if distance < best_km:
            best_km = distance
            best_order = order
            progress = 100 * cycles / total_cycles
            convergence.append(ConvergencePoint(cycles, best_km, progress))

    if convergence[-1].step != cycles:
        convergence.append(ConvergencePoint(cycles, best_km, 100))

    return SolverResult(
        algorithm="brute_force",
        order=best_order,
        distance_km=best_km,
        runtime_ms=(perf_counter() - start_time) * 1000,
        convergence=convergence,
        evaluations=cycles,
        cycles_evaluated=cycles,
    )
