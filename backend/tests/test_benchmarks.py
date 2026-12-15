"""TDD tests for the reproducible benchmark runner and 300 DPI figure generator."""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def test_run_all_benchmarks_writes_expected_schema_and_figures(tmp_path: Path) -> None:
    """Verify benchmark JSON structure, cycle counts, gaps, and 3 PNG figures."""
    from scripts.run_benchmarks import run_all_benchmarks

    json_path = tmp_path / "benchmark_results.json"
    figures_dir = tmp_path / "figures"

    results = run_all_benchmarks(
        json_path=json_path,
        figures_dir=figures_dir,
        seed=311,
        trials=5,
        random_tour_count=10,
    )

    assert json_path.exists()
    persisted = json.loads(json_path.read_text(encoding="utf-8"))
    assert persisted == results

    # 1. Generated tours summary (10 random valid tours vs GA best)
    gen = results["generated_tours"]
    assert gen["count"] >= 5
    assert len(gen["tours"]) == gen["count"]
    assert gen["shortest_km"] <= gen["mean_km"] <= gen["longest_km"]
    assert gen["sd_km"] >= 0.0
    assert gen["avg_runtime_ms"] >= 0.0
    assert gen["ga_best_km"] < gen["shortest_km"]
    for tour in gen["tours"]:
        assert tour["tour_ids"][0] == "cairo"
        assert tour["tour_ids"][-1] == "cairo"
        assert len(tour["tour_ids"]) == 28

    # 2. 27-city multi-trial algorithm comparison
    comp = results["algorithm_comparison_27"]
    assert comp["trials"] >= 5
    assert comp["city_count"] == 27
    assert comp["start_id"] == "cairo"
    rand_base = comp["random_baseline"]
    for key in ("best_km", "mean_km", "sd_km", "worst_km", "runtime_ms"):
        assert key in rand_base

    solvers = comp["solvers"]
    expected_algos = {
        "genetic_algorithm",
        "simulated_annealing",
        "hill_climbing",
        "local_beam",
        "nearest_neighbor",
    }
    assert set(solvers.keys()) == expected_algos
    for algo_data in solvers.values():
        for key in (
            "label",
            "best_km",
            "mean_km",
            "sd_km",
            "worst_km",
            "runtime_ms",
            "improvement_vs_random_pct",
            "evaluations",
            "convergence",
        ):
            assert key in algo_data
        assert algo_data["best_km"] <= algo_data["mean_km"] <= algo_data["worst_km"] + 1e-6
        assert algo_data["sd_km"] >= 0.0
        assert algo_data["improvement_vs_random_pct"] > 0.0

    # 3. Exact symmetric brute force + A* MST comparison for N = 8, 9, 10
    bf = results["brute_force_comparison"]
    assert [entry["city_count"] for entry in bf] == [8, 9, 10]
    expected_cycles = [2520, 20160, 181440]
    for entry, cycles in zip(bf, expected_cycles, strict=True):
        assert entry["unique_cycles_evaluated"] == cycles
        assert entry["optimal_km"] > 0.0
        assert entry["optimal_tour_ids"][0] == "cairo"
        assert entry["optimal_tour_ids"][-1] == "cairo"
        assert entry["astar_exact"]["matches_brute_force"] is True
        assert entry["astar_exact"]["pruning_ratio_vs_brute_force"] > 1.0
        assert set(entry["solvers"].keys()) == expected_algos
        for sdata in entry["solvers"].values():
            assert sdata["distance_km"] >= entry["optimal_km"] - 1e-6
            assert sdata["optimality_gap_pct"] >= -1e-6

    assert [row["city_count"] for row in results["astar_scaling"]] == [8, 9, 10, 11, 12]

    # 4. City-ordering sensitivity example (uncrossed vs crossing)
    order_ex = results["order_sensitivity_example"]
    assert order_ex["ordered_km"] < order_ex["crossed_km"]
    assert order_ex["delta_km"] > 0.0
    assert order_ex["pct_increase"] > 0.0
    assert order_ex["ordered_tour_ids"][0] == order_ex["ordered_tour_ids"][-1]
    assert order_ex["crossed_tour_ids"][0] == order_ex["crossed_tour_ids"][-1]

    # 5. All three 300 DPI PNG figures generated and non-empty
    expected_figs = [
        "fig1_algorithm_comparison_27.png",
        "fig2_convergence_curves_27.png",
        "fig3_brute_force_optimality_8_9_10.png",
    ]
    for fname in expected_figs:
        fig_file = figures_dir / fname
        assert fig_file.exists(), f"Missing generated figure: {fname}"
        assert fig_file.stat().st_size > 10_000
