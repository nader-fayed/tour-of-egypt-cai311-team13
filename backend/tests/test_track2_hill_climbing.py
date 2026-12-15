"""Standalone unit tests for Track 2 (Nader Fayed): 2-Opt Hill Climbing & O(1) Edge Reversal."""

from pathlib import Path

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, validate_closed_tour
from app.solvers.hill_climbing import solve_hill_climbing_2opt

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "egypt_governorates.csv"


def test_track2_hill_climbing_solves_27_governorates():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)
    res = solve_hill_climbing_2opt(mat, start_index=0, seed=311, restarts=8)
    validate_closed_tour(res.order, len(cities), start_index=0)
    assert res.distance_km < 3050.0
    assert len(res.convergence) >= 2
    assert len(res.snapshots) >= 2


def test_track2_hill_climbing_is_seed_reproducible():
    cities = load_governorates_from_csv(DATA_PATH)
    mat = build_distance_matrix(cities)
    r1 = solve_hill_climbing_2opt(mat, start_index=5, seed=123, restarts=6)
    r2 = solve_hill_climbing_2opt(mat, start_index=5, seed=123, restarts=6)
    assert r1.order == r2.order
    assert r1.distance_km == r2.distance_km
