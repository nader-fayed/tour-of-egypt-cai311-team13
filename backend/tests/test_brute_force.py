from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km, validate_tour
from app.models import Governorate
from app.solvers.brute_force import (
    BRUTE_FORCE_MAX_CITIES,
    MAX_BRUTE_FORCE_CITIES,
    solve_brute_force,
)
from app.solvers.genetic_algorithm import solve_genetic_algorithm
from app.solvers.hill_climbing import solve_hill_climbing_2opt
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.simulated_annealing import solve_simulated_annealing

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"

lat_st = st.floats(min_value=-85.0, max_value=85.0, allow_nan=False, allow_infinity=False)
lon_st = st.floats(min_value=-175.0, max_value=175.0, allow_nan=False, allow_infinity=False)


@st.composite
def metric_instance(draw: st.DrawFn) -> tuple[list[list[float]], int]:
    n = draw(st.integers(min_value=3, max_value=7))
    start_index = draw(st.integers(min_value=0, max_value=n - 1))
    cities = [
        Governorate(
            id=f"c{i}",
            governorate=f"Gov {i}",
            capital=f"Cap {i}",
            region="Test",
            latitude=draw(lat_st),
            longitude=draw(lon_st),
        )
        for i in range(n)
    ]
    return build_distance_matrix(cities), start_index


def test_brute_force_enforces_city_count_bounds():
    assert BRUTE_FORCE_MAX_CITIES == 10
    assert MAX_BRUTE_FORCE_CITIES == 10

    cities = load_governorates_from_csv(DATA_PATH)
    mat_11 = build_distance_matrix(cities[:11])
    with pytest.raises(ValueError, match="10"):
        solve_brute_force(mat_11, start_index=0)

    mat_2 = build_distance_matrix(cities[:2])
    with pytest.raises(ValueError, match="3"):
        solve_brute_force(mat_2, start_index=0)


@pytest.mark.parametrize(
    ("num_cities", "expected_cycles"),
    [
        (8, 2520),
        (9, 20160),
        (10, 181440),
    ],
)
def test_brute_force_exact_unique_cycle_counts_8_to_10_cities(
    num_cities: int,
    expected_cycles: int,
):
    cities = load_governorates_from_csv(DATA_PATH)[:num_cities]
    mat = build_distance_matrix(cities)

    bf = solve_brute_force(mat, start_index=0)

    validate_tour(bf.order, expected_indices=num_cities, start_index=0)
    assert bf.algorithm == "brute_force"
    assert bf.cycles_evaluated == expected_cycles
    assert bf.evaluations == expected_cycles
    assert bf.distance_km == pytest.approx(evaluate_tour_km(bf.order, mat), abs=1e-6)


@given(instance=metric_instance())
@settings(max_examples=40, deadline=None)
def test_property_optimality_oracle_on_random_metric_instances(
    instance: tuple[list[list[float]], int],
):
    mat, start_index = instance
    n = len(mat)
    bf = solve_brute_force(mat, start_index=start_index)
    validate_tour(bf.order, expected_indices=n, start_index=start_index)

    ga = solve_genetic_algorithm(mat, start_index=start_index, seed=311)
    sa = solve_simulated_annealing(mat, start_index=start_index, seed=311)
    hc = solve_hill_climbing_2opt(mat, start_index=start_index, seed=311)
    nn = solve_nearest_neighbor(mat, start_index=start_index, seed=311)

    for res in (ga, sa, hc, nn):
        validate_tour(res.order, expected_indices=n, start_index=start_index)
        assert res.distance_km == pytest.approx(evaluate_tour_km(res.order, mat), abs=1e-6)
        assert res.distance_km >= bf.distance_km - 1e-6

    assert ga.distance_km <= bf.distance_km + 1e-6
