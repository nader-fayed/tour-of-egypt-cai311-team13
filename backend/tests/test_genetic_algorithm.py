from pathlib import Path

import pytest

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km, validate_tour
from app.solvers.genetic_algorithm import generate_ga_tour_batch, solve_genetic_algorithm
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.random_sampler import generate_random_tours

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"


def test_genetic_algorithm_solves_27_cities_under_budget():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    rand_batch = generate_random_tours(mat, count=10, start_index=0, seed=311)
    nn = solve_nearest_neighbor(mat, start_index=0, seed=311)
    ga = solve_genetic_algorithm(mat, start_index=0, seed=311)

    validate_tour(ga.order, expected_indices=27, start_index=0)
    assert ga.algorithm == "genetic_algorithm"
    assert ga.distance_km == pytest.approx(evaluate_tour_km(ga.order, mat), abs=1e-6)
    assert ga.distance_km < rand_batch.mean_distance_km
    assert ga.distance_km < nn.distance_km
    assert ga.runtime_ms < 500.0
    assert ga.evaluations > 0

    assert len(ga.convergence) >= 10
    assert ga.convergence[-1].distance_km == pytest.approx(ga.distance_km, abs=1e-6)
    for prev, curr in zip(ga.convergence, ga.convergence[1:], strict=False):
        assert curr.distance_km <= prev.distance_km + 1e-9


def test_genetic_algorithm_is_reproducible_with_seed():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    ga1 = solve_genetic_algorithm(mat, start_index=2, seed=2026)
    ga2 = solve_genetic_algorithm(mat, start_index=2, seed=2026)

    assert ga1.order == ga2.order
    assert ga1.distance_km == ga2.distance_km


def test_genetic_algorithm_batch_meets_1500ms_nfr():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)
    rand_batch = generate_random_tours(mat, count=10, start_index=0, seed=42)

    tours = generate_ga_tour_batch(mat, count=10, start_index=0, seed=42)

    assert len(tours) == 10
    total_ms = sum(t.runtime_ms for t in tours)
    assert total_ms < 1500.0
    for t in tours:
        validate_tour(t.order, expected_indices=27, start_index=0)
        assert t.distance_km == pytest.approx(evaluate_tour_km(t.order, mat), abs=1e-6)
        assert t.distance_km < rand_batch.mean_distance_km
