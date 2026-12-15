"""FastAPI application entry point and REST endpoints for Tour of Egypt.

Holds the active governorate dataset in a thread-safe snapshot, builds
Haversine distance matrices on demand per selected city subset, and exposes
endpoints for single-solver batch generation, multi-algorithm comparison, and
exact Brute Force optimality checking.
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.data_loader import MIN_CITIES, load_governorates_from_csv, parse_governorates_csv_bytes
from app.distance import build_distance_matrix
from app.models import Governorate
from app.schemas import (
    AlgorithmComparisonItem,
    AStarExactSummary,
    BruteForceOptimalTour,
    BruteForceSolverComparisonItem,
    CompareAlgorithmsRequest,
    CompareAlgorithmsResponse,
    CompareBruteForceRequest,
    CompareBruteForceResponse,
    ConvergencePointSchema,
    GeneratedTourItem,
    GovernorateListResponse,
    GovernorateSchema,
    HealthResponse,
    RandomBaselineSummary,
    SolverParamsSchema,
    TourBatchStats,
    TourGenerateRequest,
    TourGenerateResponse,
    TourLegSchema,
    TourSnapshotSchema,
)
from app.solvers.astar_mst import solve_astar_mst
from app.solvers.base import SolverResult
from app.solvers.brute_force import BRUTE_FORCE_MAX_CITIES, solve_brute_force
from app.solvers.genetic_algorithm import generate_ga_tour_batch, solve_genetic_algorithm
from app.solvers.hill_climbing import solve_hill_climbing_2opt
from app.solvers.local_beam import solve_local_beam_search
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.random_sampler import generate_random_tours
from app.solvers.simulated_annealing import solve_simulated_annealing

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "egypt_governorates.csv"
GEOJSON_PATH = PROJECT_ROOT / "data" / "egypt_governorates.geojson"

ALGORITHM_LABELS: dict[str, str] = {
    "genetic_algorithm": "Genetic Algorithm",
    "simulated_annealing": "Simulated Annealing",
    "hill_climbing": "2-Opt Hill Climbing",
    "local_beam": "Local Beam Search",
    "nearest_neighbor": "Nearest Neighbor",
    "random": "Random Valid Sampler",
    "brute_force": "Exact Brute Force",
    "astar_mst": "A* Search (MST Heuristic)",
}

# Canonical order used when benchmarking all 5 heuristic/metaheuristic solvers.
AI_SOLVER_ORDER: tuple[tuple[str, Callable[..., SolverResult]], ...] = (
    ("genetic_algorithm", solve_genetic_algorithm),
    ("simulated_annealing", solve_simulated_annealing),
    ("hill_climbing", solve_hill_climbing_2opt),
    ("local_beam", solve_local_beam_search),
    ("nearest_neighbor", solve_nearest_neighbor),
)


@dataclass(frozen=True, slots=True)
class DatasetState:
    """Atomic immutable snapshot of the active governorate dataset."""

    governorates: tuple[Governorate, ...]
    source: str


app = FastAPI(title="Tour of Egypt API", version="1.0.0")

# Allow local Vite dev server origins to call the FastAPI backend directly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize state with the bundled 27 Egyptian governorates under a mutex so
# CSV uploads swap the whole snapshot atomically.
app.state.dataset_lock = threading.Lock()
app.state.dataset = DatasetState(
    governorates=tuple(load_governorates_from_csv(DEFAULT_CSV_PATH)),
    source="default",
)


def _get_dataset() -> DatasetState:
    """Read the current dataset snapshot under the dataset lock."""
    with app.state.dataset_lock:
        return app.state.dataset


def _set_dataset(governorates: Sequence[Governorate], source: str) -> DatasetState:
    """Replace the active dataset snapshot atomically and return it."""
    snapshot = DatasetState(governorates=tuple(governorates), source=source)
    with app.state.dataset_lock:
        app.state.dataset = snapshot
    return snapshot


def _governorates_response(dataset: DatasetState) -> GovernorateListResponse:
    """Convert an internal DatasetState snapshot into an API list response."""
    return GovernorateListResponse(
        governorates=[GovernorateSchema.model_validate(g) for g in dataset.governorates],
        count=len(dataset.governorates),
        source=dataset.source,
    )


def _resolve_selection(
    active: Sequence[Governorate],
    city_ids: list[str] | None,
    start_id: str | None,
) -> tuple[list[Governorate], int, str]:
    """Validate selected cities and home anchor, returning ordered subset and start index.

    Deduplicates city_ids while preserving caller order, auto-inserts start_id
    if the caller omitted it from city_ids, falls back to Cairo (or the first
    selected city for custom datasets) when start_id is None, and rejects subsets
    smaller than MIN_CITIES.
    """
    by_id = {g.id: g for g in active}

    if start_id is not None and start_id not in by_id:
        raise HTTPException(status_code=400, detail=f"Unknown start_id '{start_id}'")

    if city_ids is None:
        selected = list(active)
    else:
        selected = []
        seen: set[str] = set()
        for cid in city_ids:
            if cid not in by_id:
                raise HTTPException(status_code=400, detail=f"Unknown city_id '{cid}'")
            if cid not in seen:
                seen.add(cid)
                selected.append(by_id[cid])
        if start_id is not None and start_id not in seen:
            selected.insert(0, by_id[start_id])

    if len(selected) < MIN_CITIES:
        raise HTTPException(
            status_code=400,
            detail=f"At least {MIN_CITIES} cities are required for a valid tour, got {len(selected)}",
        )

    selected_ids = [g.id for g in selected]
    if start_id is not None:
        resolved_start_id = start_id
    elif "cairo" in selected_ids:
        resolved_start_id = "cairo"
    else:
        resolved_start_id = selected_ids[0]

    start_index = selected_ids.index(resolved_start_id)
    return selected, start_index, resolved_start_id


def _closed_tour_ids(order: list[int], selected: list[Governorate]) -> list[str]:
    """Map solver city indices to closed-loop IDs ending back at order[0]."""
    return [selected[idx].id for idx in order] + [selected[order[0]].id]


def _tour_legs(
    order: list[int],
    selected: list[Governorate],
    matrix: list[list[float]],
) -> list[TourLegSchema]:
    """Build ordered hop-by-hop Haversine leg records around a closed tour."""
    n = len(order)
    legs: list[TourLegSchema] = []
    for step_idx in range(n):
        src_idx = order[step_idx]
        dst_idx = order[(step_idx + 1) % n]
        src_gov = selected[src_idx]
        dst_gov = selected[dst_idx]
        legs.append(
            TourLegSchema(
                index=step_idx + 1,
                from_id=src_gov.id,
                to_id=dst_gov.id,
                from_capital=src_gov.capital,
                to_capital=dst_gov.capital,
                distance_km=round(matrix[src_idx][dst_idx], 2),
            )
        )
    return legs


def _run_batch_for_algorithm(
    algorithm: str,
    matrix: list[list[float]],
    start_index: int,
    count: int,
    seed: int | None,
    params: SolverParamsSchema | None = None,
) -> list[SolverResult]:
    """Execute K seeded runs of the chosen solver on the same distance matrix.

    Spacing trial seeds by idx * 17 keeps runs deterministic while preventing
    identical stochastic trajectories across the batch. Optional params allow
    live hyperparameter experimentation from the UI without altering defaults.
    """
    if algorithm == "random":
        return generate_random_tours(
            matrix=matrix, count=count, start_index=start_index, seed=seed
        ).tours
    if algorithm == "genetic_algorithm":
        return generate_ga_tour_batch(
            matrix=matrix,
            count=count,
            start_index=start_index,
            seed=seed,
            population_size=(
                params.population_size if params and params.population_size is not None else 48
            ),
            generations=(params.generations if params and params.generations is not None else 75),
            use_2opt_polish=(
                params.use_2opt_polish if params and params.use_2opt_polish is not None else True
            ),
        )
    if algorithm == "simulated_annealing":
        return [
            solve_simulated_annealing(
                matrix=matrix,
                start_index=start_index,
                seed=None if seed is None else seed + idx * 17,
                cooling_rate=(
                    params.cooling_rate if params and params.cooling_rate is not None else 0.995
                ),
                steps=(params.sa_steps if params and params.sa_steps is not None else 4500),
            )
            for idx in range(count)
        ]
    if algorithm == "hill_climbing":
        return [
            solve_hill_climbing_2opt(
                matrix=matrix,
                start_index=start_index,
                seed=None if seed is None else seed + idx * 17,
                restarts=(params.restarts if params and params.restarts is not None else 8),
            )
            for idx in range(count)
        ]
    if algorithm == "local_beam":
        return [
            solve_local_beam_search(
                matrix=matrix,
                start_index=start_index,
                seed=None if seed is None else seed + idx * 17,
                beam_width=(params.beam_width if params and params.beam_width is not None else 6),
                stochastic=(
                    params.stochastic_beam
                    if params and params.stochastic_beam is not None
                    else False
                ),
            )
            for idx in range(count)
        ]
    if algorithm == "nearest_neighbor":
        return [
            solve_nearest_neighbor(
                matrix=matrix,
                start_index=start_index,
                seed=None if seed is None else seed + idx * 17,
                jitter_prob=0.0 if idx == 0 else 0.15,
            )
            for idx in range(count)
        ]
    raise HTTPException(status_code=400, detail=f"Unsupported algorithm '{algorithm}'")


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return service health status and active governorate count."""
    return HealthResponse(status="ok", governorate_count=len(_get_dataset().governorates))


@app.get("/api/governorates", response_model=GovernorateListResponse)
def get_governorates() -> GovernorateListResponse:
    """Return all currently active governorates."""
    return _governorates_response(_get_dataset())


@app.post("/api/governorates/upload", response_model=GovernorateListResponse)
async def upload_governorates(
    file: Annotated[UploadFile, File(...)],
) -> GovernorateListResponse:
    """Validate and load a custom governorate CSV dataset into active session state."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    try:
        loaded = parse_governorates_csv_bytes(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _governorates_response(_set_dataset(loaded, "uploaded"))


@app.post("/api/governorates/reset", response_model=GovernorateListResponse)
def reset_governorates() -> GovernorateListResponse:
    """Restore the default 27-governorate Egyptian dataset."""
    loaded = load_governorates_from_csv(DEFAULT_CSV_PATH)
    return _governorates_response(_set_dataset(loaded, "default"))


@app.get("/api/geodata/egypt")
def get_egypt_geodata() -> FileResponse:
    """Serve the bundled 27-governorate ADM1 GeoJSON vector boundaries."""
    if not GEOJSON_PATH.exists():
        raise HTTPException(status_code=404, detail="Egypt GeoJSON file not found")
    return FileResponse(GEOJSON_PATH, media_type="application/geo+json")


@app.post("/api/tours/generate", response_model=TourGenerateResponse)
def generate_tours(payload: TourGenerateRequest) -> TourGenerateResponse:
    """Generate K ranked valid closed tours and compare against a random baseline."""
    dataset = _get_dataset()
    selected, start_index, resolved_start_id = _resolve_selection(
        dataset.governorates, payload.city_ids, payload.start_id
    )
    matrix = build_distance_matrix(selected)

    try:
        raw_tours = _run_batch_for_algorithm(
            algorithm=payload.algorithm,
            matrix=matrix,
            start_index=start_index,
            count=payload.count,
            seed=payload.seed,
            params=payload.params,
        )
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    sorted_tours = sorted(raw_tours, key=lambda res: res.distance_km)
    shortest_km = sorted_tours[0].distance_km

    ranked_items = [
        GeneratedTourItem(
            rank=rank,
            algorithm=res.algorithm,
            label=ALGORITHM_LABELS[res.algorithm],
            tour_ids=_closed_tour_ids(res.order, selected),
            distance_km=round(res.distance_km, 4),
            runtime_ms=round(res.runtime_ms, 4),
            gap_vs_best_pct=round(
                ((res.distance_km - shortest_km) / shortest_km * 100.0) if shortest_km > 0 else 0.0,
                4,
            ),
        )
        for rank, res in enumerate(sorted_tours, start=1)
    ]

    # Include a single-run GA benchmark tour alongside the requested batch so
    # random mode can still report how much an AI optimizer saves over chance.
    if payload.algorithm == "genetic_algorithm":
        ga_res = sorted_tours[0]
        best_heuristic_item = ranked_items[0]
    else:
        try:
            ga_res = solve_genetic_algorithm(matrix=matrix, start_index=start_index, seed=payload.seed)
            best_heuristic_item = GeneratedTourItem(
                rank=1,
                algorithm=ga_res.algorithm,
                label=ALGORITHM_LABELS[ga_res.algorithm],
                tour_ids=_closed_tour_ids(ga_res.order, selected),
                distance_km=round(ga_res.distance_km, 4),
                runtime_ms=round(ga_res.runtime_ms, 4),
                gap_vs_best_pct=0.0,
            )
        except NotImplementedError:
            ga_res = sorted_tours[0]
            best_heuristic_item = ranked_items[0]

    distances = [res.distance_km for res in sorted_tours]
    avg_km = sum(distances) / len(distances)
    total_ms = sum(res.runtime_ms for res in sorted_tours)

    # Compare the best tour against a fresh random mean (or in random mode,
    # compare GA's route against the generated random batch mean).
    if payload.algorithm == "random":
        random_mean_km = avg_km
        compared_best_km = ga_res.distance_km
        trace_source = ga_res
    else:
        try:
            random_baseline = generate_random_tours(
                matrix=matrix,
                count=max(10, payload.count),
                start_index=start_index,
                seed=payload.seed,
            )
            random_mean_km = random_baseline.mean_distance_km
        except NotImplementedError:
            # Lightweight fallback baseline until Track 6 (random_sampler.py) is implemented
            import random as _rng_mod
            from app.distance import evaluate_tour_km as _eval_km
            _r = _rng_mod.Random(payload.seed)
            _others = [i for i in range(len(matrix)) if i != start_index]
            _samples = []
            for _ in range(max(10, payload.count)):
                _perm = list(_others)
                _r.shuffle(_perm)
                _samples.append(_eval_km([start_index, *_perm], matrix))
            random_mean_km = sum(_samples) / len(_samples)
        compared_best_km = shortest_km
        trace_source = sorted_tours[0]

    improvement_pct = (
        ((random_mean_km - compared_best_km) / random_mean_km * 100.0)
        if random_mean_km > 0
        else 0.0
    )

    stats = TourBatchStats(
        shortest_km=round(distances[0], 4),
        average_km=round(avg_km, 4),
        longest_km=round(distances[-1], 4),
        total_time_ms=round(total_ms, 4),
        avg_time_ms=round(total_ms / len(sorted_tours), 4),
    )

    convergence = [ConvergencePointSchema.model_validate(pt) for pt in trace_source.convergence]
    playback_frames = [
        TourSnapshotSchema(
            step=snap.step,
            distance_km=round(snap.distance_km, 4),
            tour_ids=_closed_tour_ids(snap.order, selected),
            note=snap.note,
        )
        for snap in trace_source.snapshots
    ]
    best_legs = _tour_legs(sorted_tours[0].order, selected, matrix)

    return TourGenerateResponse(
        algorithm=payload.algorithm,
        start_id=resolved_start_id,
        selected_cities=[GovernorateSchema.model_validate(g) for g in selected],
        tours=ranked_items,
        best_tour=ranked_items[0],
        best_heuristic_tour=best_heuristic_item,
        improvement_vs_random_pct=round(improvement_pct, 4),
        stats=stats,
        convergence_history=convergence,
        playback_frames=playback_frames,
        best_tour_legs=best_legs,
    )


@app.post("/api/compare/algorithms", response_model=CompareAlgorithmsResponse)
def compare_algorithms(payload: CompareAlgorithmsRequest) -> CompareAlgorithmsResponse:
    """Benchmark GA, SA, 2-Opt Hill Climbing, and Nearest Neighbor against random tours."""
    dataset = _get_dataset()
    selected, start_index, resolved_start_id = _resolve_selection(
        dataset.governorates, payload.city_ids, payload.start_id
    )
    matrix = build_distance_matrix(selected)

    try:
        rand_batch = generate_random_tours(
            matrix=matrix,
            count=payload.random_count,
            start_index=start_index,
            seed=payload.seed,
        )
        random_mean = rand_batch.mean_distance_km
        rand_best_km = rand_batch.best.distance_km
        rand_worst_km = rand_batch.worst.distance_km
        rand_count_actual = len(rand_batch.tours)
    except NotImplementedError:
        import random as _rng_mod
        from app.distance import evaluate_tour_km as _eval_km
        _r = _rng_mod.Random(payload.seed)
        _others = [i for i in range(len(matrix)) if i != start_index]
        _samples = []
        for _ in range(payload.random_count):
            _perm = list(_others)
            _r.shuffle(_perm)
            _samples.append(_eval_km([start_index, *_perm], matrix))
        random_mean = sum(_samples) / len(_samples)
        rand_best_km = min(_samples)
        rand_worst_km = max(_samples)
        rand_count_actual = len(_samples)

    # Run every implemented AI solver for payload.trials seeded repeats, skipping
    # teammate TODO tracks until they are implemented.
    items: list[AlgorithmComparisonItem] = []
    for algo_key, solver_fn in AI_SOLVER_ORDER:
        try:
            trial_results = [
                solver_fn(
                    matrix=matrix,
                    start_index=start_index,
                    seed=None if payload.seed is None else payload.seed + idx * 17,
                )
                for idx in range(payload.trials)
            ]
        except NotImplementedError:
            continue
        best_res = min(trial_results, key=lambda r: r.distance_km)
        mean_km = sum(r.distance_km for r in trial_results) / len(trial_results)
        worst_km = max(r.distance_km for r in trial_results)
        avg_ms = sum(r.runtime_ms for r in trial_results) / len(trial_results)
        improvement = (
            ((random_mean - best_res.distance_km) / random_mean * 100.0) if random_mean > 0 else 0.0
        )

        items.append(
            AlgorithmComparisonItem(
                rank=0,
                algorithm=algo_key,
                label=ALGORITHM_LABELS[algo_key],
                tour_ids=_closed_tour_ids(best_res.order, selected),
                distance_km=round(best_res.distance_km, 4),
                mean_distance_km=round(mean_km, 4),
                worst_distance_km=round(worst_km, 4),
                runtime_ms=round(avg_ms, 4),
                evaluations=best_res.evaluations,
                improvement_vs_random_pct=round(improvement, 4),
                convergence=[
                    ConvergencePointSchema.model_validate(pt) for pt in best_res.convergence
                ],
            )
        )

    items.sort(key=lambda item: item.distance_km)
    ranked = [item.model_copy(update={"rank": rank}) for rank, item in enumerate(items, start=1)]

    return CompareAlgorithmsResponse(
        start_id=resolved_start_id,
        trials=payload.trials,
        selected_cities=[GovernorateSchema.model_validate(g) for g in selected],
        random_baseline=RandomBaselineSummary(
            count=rand_count_actual,
            best_km=round(rand_best_km, 4),
            mean_km=round(rand_worst_km if False else random_mean, 4),
            worst_km=round(rand_worst_km, 4),
        ),
        results=ranked,
    )


@app.post("/api/compare/brute-force", response_model=CompareBruteForceResponse)
def compare_brute_force(payload: CompareBruteForceRequest) -> CompareBruteForceResponse:
    """Run exact symmetric Brute Force (3 <= N <= 10) and measure heuristic optimality gaps."""
    dataset = _get_dataset()
    selected, start_index, resolved_start_id = _resolve_selection(
        dataset.governorates, payload.city_ids, payload.start_id
    )
    # Enforce the Brute Force city ceiling before computing the exact ground
    # truth and measuring each heuristic solver's optimality gap against it.
    if len(selected) > BRUTE_FORCE_MAX_CITIES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Brute force exact solver requires between {MIN_CITIES} and "
                f"{BRUTE_FORCE_MAX_CITIES} cities (got {len(selected)})"
            ),
        )

    matrix = build_distance_matrix(selected)
    try:
        bf_res = solve_brute_force(matrix=matrix, start_index=start_index)
        astar_res = solve_astar_mst(matrix=matrix, start_index=start_index)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    optimal_km = bf_res.distance_km
    pruning_ratio = (
        bf_res.cycles_evaluated / astar_res.evaluations if astar_res.evaluations > 0 else 1.0
    )

    solver_items: list[BruteForceSolverComparisonItem] = []
    for algo_key, solver_fn in AI_SOLVER_ORDER:
        try:
            res = solver_fn(matrix=matrix, start_index=start_index, seed=payload.seed)
        except NotImplementedError:
            continue
        gap_km = res.distance_km - optimal_km
        gap_pct = (gap_km / optimal_km * 100.0) if optimal_km > 0 else 0.0
        solver_items.append(
            BruteForceSolverComparisonItem(
                algorithm=algo_key,
                label=ALGORITHM_LABELS[algo_key],
                tour_ids=_closed_tour_ids(res.order, selected),
                distance_km=round(res.distance_km, 4),
                runtime_ms=round(res.runtime_ms, 4),
                evaluations=res.evaluations,
                gap_km=round(max(0.0, gap_km), 4),
                optimality_gap_pct=round(max(0.0, gap_pct), 4),
                is_optimal=abs(gap_km) <= 1e-6,
            )
        )

    return CompareBruteForceResponse(
        start_id=resolved_start_id,
        city_count=len(selected),
        unique_cycles_evaluated=bf_res.cycles_evaluated,
        optimal_tour=BruteForceOptimalTour(
            algorithm="brute_force",
            label=ALGORITHM_LABELS["brute_force"],
            tour_ids=_closed_tour_ids(bf_res.order, selected),
            distance_km=round(bf_res.distance_km, 4),
            runtime_ms=round(bf_res.runtime_ms, 4),
            unique_cycles_evaluated=bf_res.cycles_evaluated,
        ),
        astar_exact=AStarExactSummary(
            algorithm="astar_mst",
            label=ALGORITHM_LABELS["astar_mst"],
            tour_ids=_closed_tour_ids(astar_res.order, selected),
            distance_km=round(astar_res.distance_km, 4),
            runtime_ms=round(astar_res.runtime_ms, 4),
            nodes_expanded=astar_res.evaluations,
            peak_frontier=astar_res.peak_frontier,
            pruning_ratio_vs_brute_force=round(pruning_ratio, 2),
        ),
        solvers=solver_items,
        selected_cities=[GovernorateSchema.model_validate(g) for g in selected],
    )
