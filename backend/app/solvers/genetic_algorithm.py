"""Genetic Algorithm: keep many routes, let the short ones have "children"."""

import random  # lets us make random choices
import time  # lets us measure how long we take
from collections.abc import Sequence  # means "a list-like thing"

from app.distance import evaluate_tour_km  # measures a round trip in km
from app.solvers.base import (  # tools the project already gives us
    ConvergencePoint,  # one dot on the progress chart
    SolverResult,  # the answer package the app expects
    TourSnapshot,  # one picture of the route, for map replay
    downsample_convergence,  # keeps only some chart dots
    downsample_snapshots,  # keeps only some map pictures
    two_opt_polish,  # untangles crossed roads in a route
    validate_solver_inputs,  # checks that the input makes sense
)


def solve_genetic_algorithm(
    matrix: Sequence[Sequence[float]],  # table of distances between cities
    start_index: int = 0,  # home city
    seed: int | None = None,  # same seed = same random choices
    population_size: int = 80,  # how many routes we keep
    generations: int = 160,  # how many rounds of children
    mutation_rate: float = 0.15,  # 15% chance a child changes
    elite_size: int = 4,  # how many champions survive unchanged
    use_2opt_polish: bool = True,  # untangle the winner at the end?
) -> SolverResult:
    """Find a short round trip."""
    n = validate_solver_inputs(matrix, start_index)  # n = number of cities
    started = time.perf_counter()  # start the stopwatch
    rng = random.Random(seed)  # our own dice
    others = [c for c in range(n) if c != start_index]  # every city except home

    def km(route):  # score a route: smaller is better
        return evaluate_tour_km(route, matrix)

    def pick():  # choose one parent
        return min(rng.sample(population, 4), key=km)  # best of 4 random routes

    def cross(mum, dad):  # make a child from two parents
        i, j = sorted(rng.sample(range(1, n), 2))  # two random cut places
        piece = mum[i : j + 1]  # copy this chunk from mum
        rest = [c for c in dad[1:] if c not in piece]  # other cities, in dad's order
        return [start_index] + rest[: i - 1] + piece + rest[i - 1 :]  # join them

    def mutate(route):  # sometimes change a child a little
        if rng.random() < mutation_rate:  # roll the dice
            i, j = sorted(rng.sample(range(1, n), 2))  # pick a section
            route[i : j + 1] = reversed(route[i : j + 1])  # flip it backwards
        return route  # give the child back

    population = [  # the first generation:
        [start_index] + rng.sample(others, len(others))  # home, then shuffled cities
        for _ in range(max(population_size, 4))  # at least 4, so pick() works
    ]
    best = min(population, key=km)  # best route so far
    evaluations = len(population)  # number of routes we have made
    convergence = [ConvergencePoint(0, km(best), 0.0)]  # first chart dot
    snapshots = [TourSnapshot(0, km(best), list(best), "Start")]  # first picture

    for round_number in range(1, generations + 1):  # repeat for each generation
        population.sort(key=km)  # shortest routes first
        children = population[:elite_size]  # champions go straight through
        while len(children) < len(population):  # until the new group is full
            children.append(mutate(cross(pick(), pick())))  # 2 parents, 1 child
            evaluations += 1  # count the new child
        population = children  # the children replace the old group

        leader = min(population, key=km)  # best of this generation
        if km(leader) < km(best):  # did we beat our record?
            best = list(leader)  # remember it
            snapshots.append(TourSnapshot(round_number, km(best), list(best), "New best"))
        progress = 100 * round_number / generations  # percent finished
        convergence.append(ConvergencePoint(round_number, km(best), progress))

    if use_2opt_polish:  # final tidy-up
        best, extra = two_opt_polish(best, matrix)  # remove bad crossings
        evaluations += extra  # count that work too
        convergence.append(ConvergencePoint(generations + 1, km(best), 100.0))
        snapshots.append(TourSnapshot(generations + 1, km(best), list(best), "Polished"))

    return SolverResult(  # hand the answer back to the app
        algorithm="genetic_algorithm",  # our name
        order=best,  # the route
        distance_km=km(best),  # its length
        runtime_ms=(time.perf_counter() - started) * 1000,  # time taken
        convergence=downsample_convergence(convergence),  # chart data
        evaluations=evaluations,  # work done
        snapshots=downsample_snapshots(snapshots),  # map replay
    )


def generate_ga_tour_batch(
    matrix: Sequence[Sequence[float]],  # distance table
    count: int = 10,  # how many answers we want
    start_index: int = 0,  # home city
    seed: int | None = None,  # random seed
    population_size: int = 48,  # smaller, so it runs faster
    generations: int = 75,  # fewer rounds, also faster
    use_2opt_polish: bool = True,  # untangle each winner?
) -> list[SolverResult]:
    """Run the algorithm several times."""
    return [  # a list of answers
        solve_genetic_algorithm(
            matrix,
            start_index=start_index,
            seed=None if seed is None else seed + k * 17,  # different dice each run
            population_size=population_size,
            generations=generations,
            use_2opt_polish=use_2opt_polish,
        )
        for k in range(count)  # do it "count" times
    ]