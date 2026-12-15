from fastapi.testclient import TestClient

from app.main import app


def test_health_includes_active_governorate_count():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["governorate_count"] == 27


def test_get_governorates_returns_all_27_egyptian_governorates():
    client = TestClient(app)
    res = client.get("/api/governorates")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 27
    assert data["source"] == "default"
    assert len(data["governorates"]) == 27
    first = data["governorates"][0]
    assert {"id", "governorate", "capital", "region", "latitude", "longitude"} <= set(first.keys())


def test_get_geodata_egypt_returns_27_adm1_geojson_features():
    client = TestClient(app)
    res = client.get("/api/geodata/egypt")
    assert res.status_code == 200
    geojson = res.json()
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 27


def test_upload_and_reset_governorates_csv():
    client = TestClient(app)
    try:
        bad_res = client.post(
            "/api/governorates/upload",
            files={"file": ("bad.csv", b"name,lat,lon\nA,30,31\n", "text/csv")},
        )
        assert bad_res.status_code == 400
        assert "Missing required columns" in bad_res.json()["detail"]

        valid_csv = (
            b"governorate,capital,latitude,longitude\n"
            b"Alpha,Alpha City,30.0,31.0\n"
            b"Beta,Beta City,31.0,30.0\n"
            b"Gamma,Gamma City,29.0,32.0\n"
            b"Delta,Delta City,28.0,31.5\n"
        )
        ok_res = client.post(
            "/api/governorates/upload",
            files={"file": ("custom.csv", valid_csv, "text/csv")},
        )
        assert ok_res.status_code == 200
        uploaded = ok_res.json()
        assert uploaded["count"] == 4
        assert uploaded["source"] == "uploaded"

        health = client.get("/api/health").json()
        assert health["governorate_count"] == 4
    finally:
        reset_res = client.post("/api/governorates/reset")
        assert reset_res.status_code == 200
        assert reset_res.json()["count"] == 27
        assert reset_res.json()["source"] == "default"


def test_tours_generate_returns_ranked_closed_tours_and_heuristic_baseline():
    client = TestClient(app)
    res = client.post(
        "/api/tours/generate",
        json={"count": 8, "start_id": "cairo", "algorithm": "random", "seed": 42},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["start_id"] == "cairo"
    assert len(data["selected_cities"]) == 27
    assert len(data["tours"]) == 8

    for idx, tour in enumerate(data["tours"], start=1):
        assert tour["rank"] == idx
        assert tour["tour_ids"][0] == "cairo"
        assert tour["tour_ids"][-1] == "cairo"
        assert len(tour["tour_ids"]) == 28
        assert len(set(tour["tour_ids"][:-1])) == 27

    distances = [t["distance_km"] for t in data["tours"]]
    assert distances == sorted(distances)
    assert data["stats"]["shortest_km"] == distances[0]
    assert data["stats"]["longest_km"] == distances[-1]
    assert data["best_heuristic_tour"]["distance_km"] < data["stats"]["average_km"]


def test_tours_generate_rejects_fewer_than_three_cities():
    client = TestClient(app)
    res = client.post(
        "/api/tours/generate",
        json={"city_ids": ["cairo", "giza"], "start_id": "cairo", "count": 5},
    )
    assert res.status_code == 400


def test_tours_generate_improvement_vs_random_pct_for_ai_solvers():
    client = TestClient(app)
    for algo in ("genetic_algorithm", "simulated_annealing", "local_beam"):
        res = client.post(
            "/api/tours/generate",
            json={"count": 6, "start_id": "cairo", "algorithm": algo, "seed": 311},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["algorithm"] == algo
        assert data["improvement_vs_random_pct"] > 25.0
        assert len(data["playback_frames"]) >= 2
        assert len(data["best_tour_legs"]) == 27
        assert data["best_tour_legs"][0]["from_id"] == "cairo"
        assert data["best_tour_legs"][-1]["to_id"] == "cairo"


def test_tours_generate_accepts_optional_hyperparameters():
    client = TestClient(app)
    res = client.post(
        "/api/tours/generate",
        json={
            "count": 3,
            "start_id": "cairo",
            "algorithm": "local_beam",
            "seed": 311,
            "params": {"beam_width": 4, "stochastic_beam": True},
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["best_tour"]["distance_km"] < 3500.0


def test_tours_generate_rejects_unknown_ids_and_invalid_count():
    client = TestClient(app)
    bad_city = client.post(
        "/api/tours/generate",
        json={"city_ids": ["cairo", "giza", "unknown_city"], "start_id": "cairo", "count": 5},
    )
    assert bad_city.status_code == 400

    bad_start = client.post(
        "/api/tours/generate",
        json={"city_ids": ["cairo", "giza", "alexandria"], "start_id": "atlantis", "count": 5},
    )
    assert bad_start.status_code == 400

    zero_count = client.post("/api/tours/generate", json={"count": 0})
    assert zero_count.status_code == 422

    over_count = client.post("/api/tours/generate", json={"count": 201})
    assert over_count.status_code == 422


def test_compare_algorithms_returns_all_five_solvers_and_random_baseline():
    client = TestClient(app)
    res = client.post(
        "/api/compare/algorithms",
        json={"start_id": "cairo", "trials": 3, "seed": 311},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["start_id"] == "cairo"
    assert data["random_baseline"]["mean_km"] > 0
    algos = {item["algorithm"]: item for item in data["results"]}
    assert set(algos.keys()) == {
        "genetic_algorithm",
        "simulated_annealing",
        "hill_climbing",
        "local_beam",
        "nearest_neighbor",
    }
    for item in data["results"]:
        assert item["tour_ids"][0] == "cairo"
        assert item["tour_ids"][-1] == "cairo"
        assert len(item["tour_ids"]) == 28
        assert item["distance_km"] < data["random_baseline"]["mean_km"]
        assert item["improvement_vs_random_pct"] > 0
        assert len(item["convergence"]) >= 5


def test_compare_brute_force_succeeds_for_8_cities_and_rejects_above_10():
    client = TestClient(app)
    govs = client.get("/api/governorates").json()["governorates"]

    ids_8 = [g["id"] for g in govs[:8]]
    ok_res = client.post(
        "/api/compare/brute-force",
        json={"city_ids": ids_8, "start_id": ids_8[0], "seed": 311},
    )
    assert ok_res.status_code == 200
    bf_data = ok_res.json()
    assert bf_data["city_count"] == 8
    assert bf_data["unique_cycles_evaluated"] == 2520
    assert bf_data["optimal_tour"]["tour_ids"][0] == ids_8[0]
    assert bf_data["optimal_tour"]["tour_ids"][-1] == ids_8[0]
    assert (
        abs(bf_data["astar_exact"]["distance_km"] - bf_data["optimal_tour"]["distance_km"]) < 1e-3
    )
    assert bf_data["astar_exact"]["nodes_expanded"] < bf_data["unique_cycles_evaluated"]
    assert bf_data["astar_exact"]["pruning_ratio_vs_brute_force"] > 5.0
    assert len(bf_data["solvers"]) == 5
    for solver in bf_data["solvers"]:
        assert solver["distance_km"] >= bf_data["optimal_tour"]["distance_km"] - 1e-6
        assert solver["optimality_gap_pct"] >= -1e-6

    ids_12 = [g["id"] for g in govs[:12]]
    too_many_res = client.post(
        "/api/compare/brute-force",
        json={"city_ids": ids_12, "start_id": ids_12[0]},
    )
    assert too_many_res.status_code == 400
    assert "10" in too_many_res.json()["detail"]

    too_few_res = client.post(
        "/api/compare/brute-force",
        json={"city_ids": ids_8[:2], "start_id": ids_8[0]},
    )
    assert too_few_res.status_code == 400
