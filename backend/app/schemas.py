"""Pydantic v2 request and response schemas for the Tour of Egypt REST API.

AliasChoices fields on the request models let callers send either city_ids /
start_id / count or governorate_ids / home_id / num_tours without breaking
validation.
"""

from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

SolverName = Literal[
    "random",
    "genetic_algorithm",
    "simulated_annealing",
    "hill_climbing",
    "local_beam",
    "nearest_neighbor",
]


class HealthResponse(BaseModel):
    """Health probe payload."""

    status: str
    governorate_count: int


class GovernorateSchema(BaseModel):
    """Serialized governorate capital coordinate record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    governorate: str
    capital: str
    region: str
    latitude: float
    longitude: float


class GovernorateListResponse(BaseModel):
    """Active governorates dataset payload."""

    governorates: list[GovernorateSchema]
    count: int
    source: str


class ConvergencePointSchema(BaseModel):
    """Single optimization convergence point."""

    model_config = ConfigDict(from_attributes=True)

    step: int
    distance_km: float
    progress_pct: float


class TourSnapshotSchema(BaseModel):
    """Closed-loop tour snapshot for step-by-step playback on the Egypt map."""

    step: int
    distance_km: float
    tour_ids: list[str]
    note: str = ""


class TourLegSchema(BaseModel):
    """Single directed segment inside the best closed-loop itinerary."""

    index: int
    from_id: str
    to_id: str
    from_capital: str
    to_capital: str
    distance_km: float


class SolverParamsSchema(BaseModel):
    """Optional interactive hyperparameter overrides for live experimentation."""

    beam_width: int | None = Field(default=None, ge=2, le=20)
    stochastic_beam: bool | None = None
    restarts: int | None = Field(default=None, ge=1, le=32)
    cooling_rate: float | None = Field(default=None, gt=0.8, lt=0.9999)
    sa_steps: int | None = Field(default=None, ge=200, le=20000)
    population_size: int | None = Field(default=None, ge=10, le=160)
    generations: int | None = Field(default=None, ge=10, le=400)
    use_2opt_polish: bool | None = None


class TourGenerateRequest(BaseModel):
    """Request body for generating K ranked valid tours."""

    city_ids: list[str] | None = Field(
        default=None,
        validation_alias=AliasChoices("city_ids", "governorate_ids"),
    )
    start_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("start_id", "home_id"),
    )
    count: int = Field(
        default=10,
        ge=1,
        le=200,
        validation_alias=AliasChoices("count", "num_tours"),
    )
    algorithm: SolverName = "random"
    seed: int | None = 311
    params: SolverParamsSchema | None = None


class GeneratedTourItem(BaseModel):
    """Ranked closed-loop tour item."""

    rank: int
    algorithm: str
    label: str
    tour_ids: list[str]
    distance_km: float
    runtime_ms: float
    gap_vs_best_pct: float


class TourBatchStats(BaseModel):
    """Aggregate distance and latency statistics across K generated tours."""

    shortest_km: float
    average_km: float
    longest_km: float
    total_time_ms: float
    avg_time_ms: float


class TourGenerateResponse(BaseModel):
    """Response payload for /api/tours/generate."""

    algorithm: str
    start_id: str
    selected_cities: list[GovernorateSchema]
    tours: list[GeneratedTourItem]
    best_tour: GeneratedTourItem
    best_heuristic_tour: GeneratedTourItem
    improvement_vs_random_pct: float
    stats: TourBatchStats
    convergence_history: list[ConvergencePointSchema]
    playback_frames: list[TourSnapshotSchema] = Field(default_factory=list)
    best_tour_legs: list[TourLegSchema] = Field(default_factory=list)


class CompareAlgorithmsRequest(BaseModel):
    """Request body for benchmarking the 4 AI solvers against a random baseline."""

    city_ids: list[str] | None = Field(
        default=None,
        validation_alias=AliasChoices("city_ids", "governorate_ids"),
    )
    start_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("start_id", "home_id"),
    )
    trials: int = Field(default=5, ge=1, le=50)
    random_count: int = Field(default=10, ge=1, le=200)
    seed: int | None = 311


class RandomBaselineSummary(BaseModel):
    """Summary metrics for the random valid tour baseline."""

    count: int
    best_km: float
    mean_km: float
    worst_km: float


class AlgorithmComparisonItem(BaseModel):
    """Comparison metrics and convergence curve for one AI solver."""

    rank: int
    algorithm: str
    label: str
    tour_ids: list[str]
    distance_km: float
    mean_distance_km: float
    worst_distance_km: float
    runtime_ms: float
    evaluations: int
    improvement_vs_random_pct: float
    convergence: list[ConvergencePointSchema]


class CompareAlgorithmsResponse(BaseModel):
    """Response payload for /api/compare/algorithms."""

    start_id: str
    trials: int
    selected_cities: list[GovernorateSchema]
    random_baseline: RandomBaselineSummary
    results: list[AlgorithmComparisonItem]


class CompareBruteForceRequest(BaseModel):
    """Request body for exact Brute Force optimality comparison (3 <= N <= 10)."""

    city_ids: list[str] | None = Field(
        default=None,
        validation_alias=AliasChoices("city_ids", "governorate_ids"),
    )
    start_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("start_id", "home_id"),
    )
    seed: int | None = 311


class BruteForceOptimalTour(BaseModel):
    """Exact optimal tour produced by symmetric Brute Force."""

    algorithm: str
    label: str
    tour_ids: list[str]
    distance_km: float
    runtime_ms: float
    unique_cycles_evaluated: int


class AStarExactSummary(BaseModel):
    """Exact optimal tour produced by A* Search with an admissible MST heuristic."""

    algorithm: str
    label: str
    tour_ids: list[str]
    distance_km: float
    runtime_ms: float
    nodes_expanded: int
    peak_frontier: int
    pruning_ratio_vs_brute_force: float


class BruteForceSolverComparisonItem(BaseModel):
    """Heuristic solver evaluation against the exact Brute Force optimum."""

    algorithm: str
    label: str
    tour_ids: list[str]
    distance_km: float
    runtime_ms: float
    evaluations: int
    gap_km: float
    optimality_gap_pct: float
    is_optimal: bool


class CompareBruteForceResponse(BaseModel):
    """Response payload for /api/compare/brute-force."""

    start_id: str
    city_count: int
    unique_cycles_evaluated: int
    optimal_tour: BruteForceOptimalTour
    astar_exact: AStarExactSummary
    solvers: list[BruteForceSolverComparisonItem]
    selected_cities: list[GovernorateSchema]
