"""Track 5 (Seif Ahmed Ahmed): exact A* search with Prim's minimum spanning tree."""

from collections.abc import Sequence
from heapq import heappop, heappush
from time import perf_counter

from app.solvers.base import ConvergencePoint, SolverResult, validate_solver_inputs

ASTAR_MAX_CITIES = 12


def _mst_cost(matrix, cities):
    """Use Prim's algorithm to connect the remaining cities as cheaply as possible."""
    first = cities[0]
    cheapest = {city: matrix[first][city] for city in cities[1:]}
    total = 0.0

    while cheapest:
        # Add the closest city, then update the cost of reaching each other city.
        next_city = min(cheapest, key=cheapest.get)
        total += cheapest.pop(next_city)
        for city in cheapest:
            cheapest[city] = min(cheapest[city], matrix[next_city][city])

    return total


def solve_astar_mst(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    max_cities: int = ASTAR_MAX_CITIES,
    seed: int | None = None,
) -> SolverResult:
    """Expand the route with the smallest distance so far plus estimated cost left."""
    n = validate_solver_inputs(matrix, start_index)
    if n > max_cities:
        raise ValueError(f"A* MST exact solver supports at most {max_cities} cities (got {n})")

    start_time = perf_counter()
    # Bit i is 1 when city i has been visited.
    full_mask = (1 << n) - 1
    start_mask = 1 << start_index
    mst_cache = {}

    def estimate(current, visited):
        if visited == full_mask:
            return matrix[current][start_index]

        remaining = full_mask ^ visited
        cities = [city for city in range(n) if remaining & (1 << city)]
        if remaining not in mst_cache:
            mst_cache[remaining] = _mst_cost(matrix, cities)

        # A real tour must enter these cities, connect them and return home.
        enter = min(matrix[current][city] for city in cities)
        leave = min(matrix[city][start_index] for city in cities)
        return enter + mst_cache[remaining] + leave

    # Each queue entry holds (estimated total, distance so far, visited, route).
    frontier = [(estimate(start_index, start_mask), 0.0, start_mask, [start_index])]
    best_cost = {(start_index, start_mask): 0.0}
    expanded = 0
    peak_frontier = 1

    while frontier:
        priority, cost, visited, route = heappop(frontier)
        current = route[-1]
        if visited == full_mask and current == start_index:
            return SolverResult(
                algorithm="astar_mst",
                order=route[:-1],
                distance_km=cost,
                runtime_ms=(perf_counter() - start_time) * 1000,
                convergence=[ConvergencePoint(expanded, cost, 100)],
                evaluations=expanded,
                peak_frontier=peak_frontier,
            )

        if cost > best_cost[current, visited]:
            continue

        expanded += 1
        if visited == full_mask:
            # The last move returns home. The result stores home only once.
            heappush(frontier, (priority, priority, full_mask, route + [start_index]))
            continue

        for city in range(n):
            if visited & (1 << city):
                continue

            new_mask = visited | (1 << city)
            new_cost = cost + matrix[current][city]
            state = (city, new_mask)
            # The same last city and visited set have the same choices left.
            if new_cost >= best_cost.get(state, float("inf")):
                continue

            best_cost[state] = new_cost
            priority = new_cost + estimate(city, new_mask)
            heappush(frontier, (priority, new_cost, new_mask, route + [city]))

        peak_frontier = max(peak_frontier, len(frontier))

    raise ValueError("No complete tour found")
