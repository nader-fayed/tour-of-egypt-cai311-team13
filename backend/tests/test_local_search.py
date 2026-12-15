from pathlib import Path

import pytest

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km, validate_tour
from app.solvers.hill_climbing import solve_hill_climbing_2opt
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.simulated_annealing import solve_simulated_annealing

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"


def test_hill_climbing_and_sa_beat_nearest_neighbor_and_record_convergence():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    nn = solve_nearest_neighbor(mat, start_index=0, seed=311)
    hc = solve_hill_climbing_2opt(mat, start_index=0, seed=311, restarts=8)
    sa = solve_simulated_annealing(mat, start_index=0, seed=311)

    validate_tour(hc.order, expected_indices=27, start_index=0)
    validate_tour(sa.order, expected_indices=27, start_index=0)

    assert hc.algorithm == "hill_climbing"
    assert sa.algorithm == "simulated_annealing"
    assert hc.distance_km == pytest.approx(evaluate_tour_km(hc.order, mat), abs=1e-6)
    assert sa.distance_km == pytest.approx(evaluate_tour_km(sa.order, mat), abs=1e-6)

    assert hc.distance_km <= nn.distance_km
    assert sa.distance_km <= nn.distance_km
    assert hc.runtime_ms < 300.0
    assert sa.runtime_ms < 300.0

    assert len(hc.convergence) >= 5
    assert len(sa.convergence) >= 10
    assert hc.convergence[-1].distance_km <= hc.convergence[0].distance_km
    assert sa.convergence[-1].distance_km <= sa.convergence[0].distance_km
    assert hc.convergence[-1].distance_km == pytest.approx(hc.distance_km, abs=1e-6)
    assert sa.convergence[-1].distance_km == pytest.approx(sa.distance_km, abs=1e-6)


def test_local_search_solvers_are_reproducible_with_seed():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    hc1 = solve_hill_climbing_2opt(mat, start_index=5, seed=123, restarts=6)
    hc2 = solve_hill_climbing_2opt(mat, start_index=5, seed=123, restarts=6)
    assert hc1.order == hc2.order
    assert hc1.distance_km == hc2.distance_km

    sa1 = solve_simulated_annealing(mat, start_index=5, seed=123)
    sa2 = solve_simulated_annealing(mat, start_index=5, seed=123)
    assert sa1.order == sa2.order
    assert sa1.distance_km == sa2.distance_km


def test_local_search_convergence_is_monotonically_non_increasing():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)

    hc = solve_hill_climbing_2opt(mat, start_index=0, seed=77, restarts=8)
    sa = solve_simulated_annealing(mat, start_index=0, seed=77)

    for solver_res in (hc, sa):
        for prev, curr in zip(solver_res.convergence, solver_res.convergence[1:], strict=False):
            assert curr.distance_km <= prev.distance_km + 1e-9
