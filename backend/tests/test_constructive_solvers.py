from pathlib import Path

import pytest

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km, validate_tour
from app.solvers.base import ConvergencePoint, SolverResult, two_opt_polish
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.random_sampler import generate_random_tours

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"


def test_random_sampler_returns_k_valid_distinct_tours_with_stats():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    batch = generate_random_tours(mat, count=10, start_index=0, seed=42)

    assert len(batch.tours) == 10
    seen_orders: set[tuple[int, ...]] = set()
    for tour in batch.tours:
        assert isinstance(tour, SolverResult)
        validate_tour(tour.order, expected_indices=27, start_index=0)
        assert tour.distance_km == pytest.approx(evaluate_tour_km(tour.order, mat), abs=1e-6)
        assert tour.runtime_ms >= 0.0
        seen_orders.add(tuple(tour.order))

    assert len(seen_orders) == 10
    distances = [t.distance_km for t in batch.tours]
    assert batch.best.distance_km == pytest.approx(min(distances), abs=1e-9)
    assert batch.worst.distance_km == pytest.approx(max(distances), abs=1e-9)
    assert batch.mean_distance_km == pytest.approx(sum(distances) / len(distances), abs=1e-9)


def test_random_sampler_is_reproducible_with_fixed_seed():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    batch_a = generate_random_tours(mat, count=5, start_index=3, seed=311)
    batch_b = generate_random_tours(mat, count=5, start_index=3, seed=311)

    assert [t.order for t in batch_a.tours] == [t.order for t in batch_b.tours]
    assert [t.distance_km for t in batch_a.tours] == [t.distance_km for t in batch_b.tours]


def test_nearest_neighbor_beats_random_mean_and_records_convergence():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    batch = generate_random_tours(mat, count=15, start_index=0, seed=42)
    nn = solve_nearest_neighbor(mat, start_index=0, seed=42)

    validate_tour(nn.order, expected_indices=27, start_index=0)
    assert nn.algorithm == "nearest_neighbor"
    assert nn.distance_km == pytest.approx(evaluate_tour_km(nn.order, mat), abs=1e-6)
    assert nn.distance_km < batch.mean_distance_km
    assert nn.evaluations > 0
    assert len(nn.convergence) == 27
    assert all(isinstance(pt, ConvergencePoint) for pt in nn.convergence)
    assert nn.convergence[-1].distance_km == pytest.approx(nn.distance_km, abs=1e-6)


def test_two_opt_polish_improves_or_preserves_tour():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)
    batch = generate_random_tours(mat, count=1, start_index=0, seed=99)
    initial = batch.tours[0].order

    polished, evals = two_opt_polish(initial, mat)
    validate_tour(polished, expected_indices=27, start_index=0)
    assert evals > 0
    assert evaluate_tour_km(polished, mat) <= evaluate_tour_km(initial, mat) + 1e-9
