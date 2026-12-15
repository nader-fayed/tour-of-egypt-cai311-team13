"""Unit tests for the C-AI 311 curriculum solvers: Local Beam Search and A* (MST)."""

from pathlib import Path

import pytest

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km, validate_tour
from app.solvers.astar_mst import ASTAR_MAX_CITIES, solve_astar_mst
from app.solvers.brute_force import solve_brute_force
from app.solvers.local_beam import solve_local_beam_search
from app.solvers.random_sampler import generate_random_tours

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"


def _egypt_matrix(count: int = 27) -> list[list[float]]:
    govs = load_governorates_from_csv(DATA_PATH)[:count]
    return build_distance_matrix(govs)


@pytest.mark.parametrize("stochastic", [False, True])
def test_local_beam_search_finds_short_valid_deterministic_tour(stochastic: bool) -> None:
    matrix = _egypt_matrix(27)
    res1 = solve_local_beam_search(
        matrix, start_index=0, seed=311, beam_width=6, stochastic=stochastic
    )
    res2 = solve_local_beam_search(
        matrix, start_index=0, seed=311, beam_width=6, stochastic=stochastic
    )

    assert res1.algorithm == "local_beam"
    assert res1.order == res2.order
    assert abs(res1.distance_km - res2.distance_km) < 1e-9
    validate_tour(res1.order, 27, start_index=0)
    assert abs(res1.distance_km - evaluate_tour_km(res1.order, matrix)) < 1e-9

    rand_mean = generate_random_tours(matrix, count=10, start_index=0, seed=311).mean_distance_km
    assert res1.distance_km < rand_mean * 0.45
    assert len(res1.convergence) >= 3
    assert len(res1.snapshots) >= 2
    for prev, cur in zip(res1.convergence, res1.convergence[1:], strict=False):
        assert cur.distance_km <= prev.distance_km + 1e-9


def test_local_beam_search_validates_beam_width() -> None:
    matrix = _egypt_matrix(6)
    with pytest.raises(ValueError, match="beam_width"):
        solve_local_beam_search(matrix, start_index=0, beam_width=1)


@pytest.mark.parametrize("n_cities,start_idx", [(4, 0), (6, 2), (8, 0), (9, 0), (10, 0)])
def test_astar_mst_matches_brute_force_exact_optimum(n_cities: int, start_idx: int) -> None:
    matrix = _egypt_matrix(n_cities)
    bf = solve_brute_force(matrix, start_index=start_idx)
    astar = solve_astar_mst(matrix, start_index=start_idx)

    assert astar.algorithm == "astar_mst"
    validate_tour(astar.order, n_cities, start_index=start_idx)
    assert abs(astar.distance_km - bf.distance_km) < 1e-6
    assert abs(astar.distance_km - evaluate_tour_km(astar.order, matrix)) < 1e-9
    assert astar.peak_frontier >= 1
    if n_cities >= 8:
        assert astar.evaluations < bf.cycles_evaluated


def test_astar_mst_scales_beyond_brute_force_cap_and_guards_limit() -> None:
    matrix_11 = _egypt_matrix(11)
    res_11 = solve_astar_mst(matrix_11, start_index=0)
    validate_tour(res_11.order, 11, start_index=0)
    assert res_11.distance_km > 0
    assert res_11.evaluations > 0

    matrix_over = _egypt_matrix(ASTAR_MAX_CITIES + 1)
    with pytest.raises(ValueError, match="at most"):
        solve_astar_mst(matrix_over, start_index=0)
