import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.distance import (
    EARTH_RADIUS_KM,
    build_distance_matrix,
    evaluate_tour_km,
    haversine_km,
    validate_tour,
)
from app.models import Governorate

lat_st = st.floats(min_value=-90.0, max_value=90.0, allow_nan=False, allow_infinity=False)
lon_st = st.floats(min_value=-180.0, max_value=180.0, allow_nan=False, allow_infinity=False)


def _city_strategy(idx: int) -> st.SearchStrategy[Governorate]:
    return st.builds(
        Governorate,
        id=st.just(f"city_{idx}"),
        governorate=st.just(f"Gov {idx}"),
        capital=st.just(f"Cap {idx}"),
        region=st.just("Region"),
        latitude=lat_st,
        longitude=lon_st,
    )


@st.composite
def cities_and_tour(draw: st.DrawFn) -> tuple[list[Governorate], list[int], int]:
    n = draw(st.integers(min_value=3, max_value=10))
    cities = [draw(_city_strategy(i)) for i in range(n)]
    order = draw(st.permutations(list(range(n))))
    shift = draw(st.integers(min_value=0, max_value=n - 1))
    return cities, order, shift


def test_earth_radius_constant():
    assert EARTH_RADIUS_KM == 6371.0


def test_haversine_cairo_to_alexandria():
    d = haversine_km(30.0444, 31.2357, 31.2001, 29.9187)
    assert 178.0 <= d <= 183.0


def test_evaluate_tour_includes_return_to_home():
    cities = [
        Governorate("a", "A", "A", "R", 30.0, 31.0),
        Governorate("b", "B", "B", "R", 31.0, 30.0),
        Governorate("c", "C", "C", "R", 30.0, 32.0),
    ]
    mat = build_distance_matrix(cities)
    d_open = mat[0][1] + mat[1][2]
    d_closed = evaluate_tour_km([0, 1, 2], mat)
    assert d_closed == pytest.approx(d_open + mat[2][0], rel=1e-12)


@given(lat=lat_st, lon=lon_st)
def test_haversine_zero_self_distance(lat: float, lon: float):
    assert haversine_km(lat, lon, lat, lon) == 0.0


@given(lat1=lat_st, lon1=lon_st, lat2=lat_st, lon2=lon_st)
def test_haversine_symmetry_and_non_negativity(lat1: float, lon1: float, lat2: float, lon2: float):
    d12 = haversine_km(lat1, lon1, lat2, lon2)
    d21 = haversine_km(lat2, lon2, lat1, lon1)
    assert d12 >= 0.0
    assert d12 == d21


@given(
    lat1=lat_st,
    lon1=lon_st,
    lat2=lat_st,
    lon2=lon_st,
    lat3=lat_st,
    lon3=lon_st,
)
def test_haversine_triangle_inequality(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    lat3: float,
    lon3: float,
):
    d13 = haversine_km(lat1, lon1, lat3, lon3)
    d12 = haversine_km(lat1, lon1, lat2, lon2)
    d23 = haversine_km(lat2, lon2, lat3, lon3)
    assert d13 <= d12 + d23 + 1e-6


@given(data=cities_and_tour())
def test_distance_matrix_metric_invariants(data: tuple[list[Governorate], list[int], int]):
    cities, _, _ = data
    mat = build_distance_matrix(cities)
    n = len(cities)
    assert len(mat) == n
    for i in range(n):
        assert len(mat[i]) == n
        assert mat[i][i] == 0.0
        for j in range(n):
            assert mat[i][j] >= 0.0
            assert mat[i][j] == mat[j][i]
            for k in range(n):
                assert mat[i][k] <= mat[i][j] + mat[j][k] + 1e-6


@given(data=cities_and_tour())
def test_evaluate_tour_cyclic_shift_and_reversal_invariance(
    data: tuple[list[Governorate], list[int], int],
):
    cities, order, shift = data
    mat = build_distance_matrix(cities)
    base_len = evaluate_tour_km(order, mat)

    shifted = order[shift:] + order[:shift]
    reversed_tour = [order[0], *reversed(order[1:])]

    assert evaluate_tour_km(shifted, mat) == pytest.approx(base_len, rel=1e-9, abs=1e-9)
    assert evaluate_tour_km(reversed_tour, mat) == pytest.approx(base_len, rel=1e-9, abs=1e-9)


def test_validate_tour_accepts_valid_permutation():
    validate_tour([0, 2, 1], expected_indices=[0, 1, 2], start_index=0)


def test_validate_tour_rejects_duplicate_visits():
    with pytest.raises(ValueError, match="exactly once"):
        validate_tour([0, 1, 1], expected_indices=[0, 1, 2], start_index=0)


def test_validate_tour_rejects_missing_city_or_wrong_length():
    with pytest.raises(ValueError, match="exactly once|length"):
        validate_tour([0, 1], expected_indices=[0, 1, 2], start_index=0)
    with pytest.raises(ValueError, match="exactly once|length"):
        validate_tour([0, 1, 2, 0], expected_indices=[0, 1, 2], start_index=0)


def test_validate_tour_rejects_non_permutation_foreign_index():
    with pytest.raises(ValueError, match="exactly once"):
        validate_tour([0, 1, 9], expected_indices=[0, 1, 2], start_index=0)


def test_validate_tour_rejects_wrong_home_start():
    with pytest.raises(ValueError, match="home city"):
        validate_tour([1, 0, 2], expected_indices=[0, 1, 2], start_index=0)


def test_validate_tour_rejects_invalid_start_index():
    with pytest.raises(ValueError, match="start_index|home city"):
        validate_tour([0, 1, 2], expected_indices=[0, 1, 2], start_index=5)
    with pytest.raises(ValueError, match="start_index|home city"):
        validate_tour([0, 1, 2], expected_indices=[0, 1, 2], start_index=-1)
