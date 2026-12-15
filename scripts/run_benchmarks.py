"""Reproducible benchmark suite and 300 DPI publication figure generator for Tour of Egypt.

Runs seeded trials (default seed = 311) across four workloads:
1. K = 10 random baseline tours vs. a single GA optimization on 27 cities.
2. Multi-trial comparison of GA, SA, 2-Opt Hill Climbing, Nearest Neighbor, and Random.
3. Exact Brute Force optimality-gap evaluation on N = 8, 9, and 10 city subsets.
4. Visit-order sensitivity check comparing ordered vs. crossed canal/coastal routes.

Exports machine-readable JSON to docs/report/benchmark_results.json along with
three publication-ready Matplotlib figures.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

import matplotlib

# Select non-interactive Agg backend before importing pyplot so headless CLI runs succeed.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import ticker

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.data_loader import load_governorates_from_csv
from app.distance import build_distance_matrix, evaluate_tour_km
from app.models import Governorate
from app.solvers.astar_mst import solve_astar_mst
from app.solvers.brute_force import solve_brute_force
from app.solvers.genetic_algorithm import solve_genetic_algorithm
from app.solvers.hill_climbing import solve_hill_climbing_2opt
from app.solvers.local_beam import solve_local_beam_search
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.random_sampler import generate_random_tours
from app.solvers.simulated_annealing import solve_simulated_annealing

DEFAULT_CSV_PATH = REPO_ROOT / "data" / "egypt_governorates.csv"
DEFAULT_JSON_PATH = REPO_ROOT / "docs" / "report" / "benchmark_results.json"
DEFAULT_FIGURES_DIR = REPO_ROOT / "docs" / "report" / "figures"

# Accessible journal palette (strictly zero violet/purple)
COLORS = {
    "genetic_algorithm": "#D97706",  # Gold
    "genetic_algorithm_fill": "#F59E0B",
    "simulated_annealing": "#EA580C",  # Terracotta
    "simulated_annealing_fill": "#F97316",
    "hill_climbing": "#0284C7",  # Sky
    "hill_climbing_fill": "#38BDF8",
    "local_beam": "#4D7C0F",  # Papyrus Lime
    "local_beam_fill": "#84CC16",
    "nearest_neighbor": "#0D9488",  # Teal
    "nearest_neighbor_fill": "#2DD4BF",
    "brute_force": "#059669",  # Emerald
    "brute_force_fill": "#10B981",
    "astar_mst": "#0F766E",  # Deep Teal
    "random_baseline": "#B91C1C",  # Crimson
    "random_fill": "#64748B",  # Slate
    "ink": "#0F172A",
    "muted": "#475569",
    "grid": "#E2E8F0",
}

SOLVER_SPECS: tuple[tuple[str, str, Any], ...] = (
    ("genetic_algorithm", "Genetic Algorithm", solve_genetic_algorithm),
    ("simulated_annealing", "Simulated Annealing", solve_simulated_annealing),
    ("hill_climbing", "2-Opt Hill Climbing", solve_hill_climbing_2opt),
    ("local_beam", "Local Beam Search", solve_local_beam_search),
    ("nearest_neighbor", "Nearest Neighbor", solve_nearest_neighbor),
)

BRUTE_FORCE_SUBSET_IDS: tuple[str, ...] = (
    "cairo",
    "giza",
    "alexandria",
    "port_said",
    "suez",
    "faiyum",
    "minya",
    "assiut",
    "luxor",
    "aswan",
    "ismailia",
    "damietta",
)

ORDER_SENSITIVITY_ORDERED_IDS: tuple[str, ...] = (
    "cairo",
    "alexandria",
    "damietta",
    "port_said",
    "ismailia",
    "suez",
)

ORDER_SENSITIVITY_CROSSED_IDS: tuple[str, ...] = (
    "cairo",
    "port_said",
    "alexandria",
    "suez",
    "damietta",
    "ismailia",
)


def _sample_sd(values: list[float]) -> float:
    """Compute sample standard deviation, returning 0.0 for single-item lists."""
    return statistics.stdev(values) if len(values) > 1 else 0.0


def _closed_ids(order: list[int], cities: list[Governorate]) -> list[str]:
    """Append the home city ID to close a city-index tour permutation."""
    return [cities[idx].id for idx in order] + [cities[order[0]].id]


def _closed_capitals(order: list[int], cities: list[Governorate]) -> list[str]:
    """Append the home city capital name to close a city-index tour."""
    return [cities[idx].capital for idx in order] + [cities[order[0]].capital]


def _configure_matplotlib() -> None:
    """Apply consistent editorial typography, grid colors, and 300 DPI defaults."""
    plt.rcParams.update(
        {
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "axes.labelcolor": COLORS["ink"],
            "axes.titlecolor": COLORS["ink"],
            "xtick.color": COLORS["muted"],
            "ytick.color": COLORS["muted"],
            "text.color": COLORS["ink"],
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "legend.frameon": True,
            "legend.facecolor": "#FFFFFF",
            "legend.edgecolor": "#E2E8F0",
            "savefig.facecolor": "#FFFFFF",
            "savefig.dpi": 300,
        }
    )


def _compute_generated_tours(
    cities: list[Governorate],
    matrix: list[list[float]],
    start_index: int,
    count: int,
    seed: int,
) -> dict[str, Any]:
    """Sample K valid random tours, rank them by length, and compare against GA."""
    rand_batch = generate_random_tours(
        matrix=matrix, count=count, start_index=start_index, seed=seed
    )
    ranked = sorted(rand_batch.tours, key=lambda res: res.distance_km)
    distances = [res.distance_km for res in ranked]
    runtimes = [res.runtime_ms for res in ranked]

    ga_res = solve_genetic_algorithm(matrix=matrix, start_index=start_index, seed=seed)
    mean_km = statistics.mean(distances)
    ga_improvement = (
        ((mean_km - ga_res.distance_km) / mean_km * 100.0) if mean_km > 0 else 0.0
    )

    tours_payload = [
        {
            "rank": rank,
            "tour_ids": _closed_ids(res.order, cities),
            "tour_capitals": _closed_capitals(res.order, cities),
            "distance_km": round(res.distance_km, 4),
            "runtime_ms": round(res.runtime_ms, 4),
        }
        for rank, res in enumerate(ranked, start=1)
    ]

    return {
        "count": len(tours_payload),
        "seed": seed,
        "start_id": cities[start_index].id,
        "tours": tours_payload,
        "shortest_km": round(distances[0], 4),
        "mean_km": round(mean_km, 4),
        "sd_km": round(_sample_sd(distances), 4),
        "longest_km": round(distances[-1], 4),
        "avg_runtime_ms": round(statistics.mean(runtimes), 4),
        "total_runtime_ms": round(rand_batch.total_runtime_ms, 4),
        "ga_best_km": round(ga_res.distance_km, 4),
        "ga_runtime_ms": round(ga_res.runtime_ms, 4),
        "ga_evaluations": ga_res.evaluations,
        "ga_best_tour_ids": _closed_ids(ga_res.order, cities),
        "ga_best_tour_capitals": _closed_capitals(ga_res.order, cities),
        "ga_improvement_vs_random_mean_pct": round(ga_improvement, 4),
    }


def _compute_algorithm_comparison_27(
    cities: list[Governorate],
    matrix: list[list[float]],
    start_index: int,
    trials: int,
    seed: int,
) -> dict[str, Any]:
    """Run all 4 AI solvers for K seeded trials against the full 27-city random baseline."""
    rand_batch = generate_random_tours(
        matrix=matrix, count=max(10, trials), start_index=start_index, seed=seed
    )
    rand_distances = [t.distance_km for t in rand_batch.tours]
    rand_runtimes = [t.runtime_ms for t in rand_batch.tours]
    rand_mean = statistics.mean(rand_distances)

    random_baseline = {
        "label": "Random Valid Sampler",
        "count": len(rand_distances),
        "best_km": round(min(rand_distances), 4),
        "mean_km": round(rand_mean, 4),
        "sd_km": round(_sample_sd(rand_distances), 4),
        "worst_km": round(max(rand_distances), 4),
        "runtime_ms": round(statistics.mean(rand_runtimes), 4),
        "trial_distances_km": [round(d, 4) for d in rand_distances],
    }

    solvers_out: dict[str, Any] = {}
    for algo_key, label, solver_fn in SOLVER_SPECS:
        trial_results = [
            solver_fn(matrix=matrix, start_index=start_index, seed=seed + idx * 17)
            for idx in range(trials)
        ]
        distances = [r.distance_km for r in trial_results]
        runtimes = [r.runtime_ms for r in trial_results]
        evals = [r.evaluations for r in trial_results]
        best_res = min(trial_results, key=lambda r: r.distance_km)

        best_km = best_res.distance_km
        mean_km = statistics.mean(distances)
        imp_best = ((rand_mean - best_km) / rand_mean * 100.0) if rand_mean > 0 else 0.0
        imp_mean = ((rand_mean - mean_km) / rand_mean * 100.0) if rand_mean > 0 else 0.0

        solvers_out[algo_key] = {
            "label": label,
            "best_km": round(best_km, 4),
            "mean_km": round(mean_km, 4),
            "sd_km": round(_sample_sd(distances), 4),
            "worst_km": round(max(distances), 4),
            "runtime_ms": round(statistics.mean(runtimes), 4),
            "runtime_sd_ms": round(_sample_sd(runtimes), 4),
            "evaluations": round(statistics.mean(evals), 2),
            "best_evaluations": best_res.evaluations,
            "improvement_vs_random_pct": round(imp_best, 4),
            "mean_improvement_vs_random_pct": round(imp_mean, 4),
            "trial_distances_km": [round(d, 4) for d in distances],
            "best_tour_ids": _closed_ids(best_res.order, cities),
            "best_tour_capitals": _closed_capitals(best_res.order, cities),
            "convergence": [
                {
                    "step": pt.step,
                    "progress_pct": round(pt.progress_pct, 2),
                    "distance_km": round(pt.distance_km, 4),
                }
                for pt in best_res.convergence
            ],
        }

    return {
        "city_count": len(cities),
        "start_id": cities[start_index].id,
        "trials": trials,
        "seed": seed,
        "random_baseline": random_baseline,
        "solvers": solvers_out,
    }


def _compute_brute_force_comparison(
    cities: list[Governorate],
    seed: int,
) -> list[dict[str, Any]]:
    """Measure optimality gaps of all 5 AI solvers against Brute Force and A* MST on N = 8, 9, 10."""
    by_id = {g.id: g for g in cities}
    results: list[dict[str, Any]] = []

    for n in (8, 9, 10):
        subset = [by_id[cid] for cid in BRUTE_FORCE_SUBSET_IDS[:n]]
        sub_matrix = build_distance_matrix(subset)
        bf_res = solve_brute_force(sub_matrix, start_index=0)
        astar_res = solve_astar_mst(sub_matrix, start_index=0)
        optimal_km = bf_res.distance_km
        pruning_ratio = bf_res.cycles_evaluated / max(1, astar_res.evaluations)

        solvers_out: dict[str, Any] = {}
        for algo_key, label, solver_fn in SOLVER_SPECS:
            res = solver_fn(sub_matrix, start_index=0, seed=seed)
            gap_km = max(0.0, res.distance_km - optimal_km)
            gap_pct = (gap_km / optimal_km * 100.0) if optimal_km > 0 else 0.0
            solvers_out[algo_key] = {
                "label": label,
                "distance_km": round(res.distance_km, 4),
                "runtime_ms": round(res.runtime_ms, 4),
                "evaluations": res.evaluations,
                "gap_km": round(gap_km, 4),
                "optimality_gap_pct": round(gap_pct, 4),
                "is_optimal": abs(res.distance_km - optimal_km) <= 1e-6,
                "tour_ids": _closed_ids(res.order, subset),
            }

        results.append(
            {
                "city_count": n,
                "start_id": subset[0].id,
                "subset_ids": [g.id for g in subset],
                "subset_capitals": [g.capital for g in subset],
                "unique_cycles_evaluated": bf_res.cycles_evaluated,
                "optimal_km": round(optimal_km, 4),
                "runtime_ms": round(bf_res.runtime_ms, 4),
                "optimal_tour_ids": _closed_ids(bf_res.order, subset),
                "optimal_tour_capitals": _closed_capitals(bf_res.order, subset),
                "astar_exact": {
                    "label": "A* Search (MST Heuristic)",
                    "distance_km": round(astar_res.distance_km, 4),
                    "runtime_ms": round(astar_res.runtime_ms, 4),
                    "nodes_expanded": astar_res.evaluations,
                    "peak_frontier": astar_res.peak_frontier,
                    "pruning_ratio_vs_brute_force": round(pruning_ratio, 2),
                    "matches_brute_force": abs(astar_res.distance_km - optimal_km)
                    <= 1e-6,
                },
                "solvers": solvers_out,
            }
        )

    return results


def _compute_astar_scaling(cities: list[Governorate]) -> list[dict[str, Any]]:
    """Measure A* (MST heuristic) node expansions and runtime across N = 8..12."""
    by_id = {g.id: g for g in cities}
    out: list[dict[str, Any]] = []
    for n in (8, 9, 10, 11, 12):
        subset = [by_id[cid] for cid in BRUTE_FORCE_SUBSET_IDS[:n]]
        sub_matrix = build_distance_matrix(subset)
        astar_res = solve_astar_mst(sub_matrix, start_index=0)
        bf_cycles = math.factorial(n - 1) // 2
        out.append(
            {
                "city_count": n,
                "unique_cycles_theoretical": bf_cycles,
                "optimal_km": round(astar_res.distance_km, 4),
                "runtime_ms": round(astar_res.runtime_ms, 4),
                "nodes_expanded": astar_res.evaluations,
                "peak_frontier": astar_res.peak_frontier,
                "pruning_ratio_vs_cycles": round(
                    bf_cycles / max(1, astar_res.evaluations), 2
                ),
            }
        )
    return out


def _compute_order_sensitivity(cities: list[Governorate]) -> dict[str, Any]:
    """Compare a clean coastal/canal 6-city loop against a crossed visit order."""
    by_id = {g.id: g for g in cities}
    subset = [by_id[cid] for cid in ORDER_SENSITIVITY_ORDERED_IDS]
    id_to_idx = {g.id: idx for idx, g in enumerate(subset)}
    sub_matrix = build_distance_matrix(subset)

    def build_segments(tour_ids: tuple[str, ...]) -> tuple[float, list[dict[str, Any]]]:
        order = [id_to_idx[cid] for cid in tour_ids]
        total_km = evaluate_tour_km(order, sub_matrix)
        closed = [*order, order[0]]
        segments = []
        for idx in range(len(order)):
            u, v = closed[idx], closed[idx + 1]
            segments.append(
                {
                    "from_id": subset[u].id,
                    "from_capital": subset[u].capital,
                    "to_id": subset[v].id,
                    "to_capital": subset[v].capital,
                    "distance_km": round(sub_matrix[u][v], 4),
                }
            )
        return total_km, segments

    ordered_km, ordered_segments = build_segments(ORDER_SENSITIVITY_ORDERED_IDS)
    crossed_km, crossed_segments = build_segments(ORDER_SENSITIVITY_CROSSED_IDS)
    delta_km = crossed_km - ordered_km
    pct_increase = (delta_km / ordered_km * 100.0) if ordered_km > 0 else 0.0

    return {
        "cities": [
            {
                "id": g.id,
                "capital": g.capital,
                "latitude": g.latitude,
                "longitude": g.longitude,
            }
            for g in subset
        ],
        "ordered_tour_ids": [
            *ORDER_SENSITIVITY_ORDERED_IDS,
            ORDER_SENSITIVITY_ORDERED_IDS[0],
        ],
        "crossed_tour_ids": [
            *ORDER_SENSITIVITY_CROSSED_IDS,
            ORDER_SENSITIVITY_CROSSED_IDS[0],
        ],
        "ordered_km": round(ordered_km, 4),
        "crossed_km": round(crossed_km, 4),
        "delta_km": round(delta_km, 4),
        "pct_increase": round(pct_increase, 4),
        "ordered_segments": ordered_segments,
        "crossed_segments": crossed_segments,
    }


def _plot_fig1_algorithm_comparison(comp: dict[str, Any], out_path: Path) -> None:
    """Plot Figure 1: 27-city solution quality bars alongside speed-accuracy scatter."""
    _configure_matplotlib()
    fig, (ax_dist, ax_pareto) = plt.subplots(
        1, 2, figsize=(12.8, 5.2), layout="constrained", dpi=300
    )

    order_keys = [
        "genetic_algorithm",
        "simulated_annealing",
        "hill_climbing",
        "local_beam",
        "nearest_neighbor",
        "random_baseline",
    ]
    labels = [
        "Genetic Algorithm",
        "Simulated Annealing",
        "2-Opt Hill Climbing",
        "Local Beam Search",
        "Nearest Neighbor",
        "Random Baseline",
    ]
    palette = [
        COLORS["genetic_algorithm"],
        COLORS["simulated_annealing"],
        COLORS["hill_climbing"],
        COLORS["local_beam"],
        COLORS["nearest_neighbor"],
        COLORS["random_baseline"],
    ]

    entries = [
        comp["solvers"][k] if k != "random_baseline" else comp["random_baseline"]
        for k in order_keys
    ]
    means = [e["mean_km"] for e in entries]
    sds = [e["sd_km"] for e in entries]
    bests = [e["best_km"] for e in entries]
    y_pos = list(range(len(order_keys)))

    ax_dist.barh(
        y_pos,
        means,
        xerr=sds,
        height=0.56,
        color=palette,
        alpha=0.82,
        edgecolor=COLORS["ink"],
        linewidth=0.6,
        error_kw={"ecolor": COLORS["ink"], "elinewidth": 1.3, "capsize": 4},
        label="Mean ± SD",
        zorder=2,
    )

    for idx, entry in enumerate(entries):
        trials_pts = entry["trial_distances_km"]
        jitter_offsets = [
            (i - (len(trials_pts) - 1) / 2.0) * 0.024 for i in range(len(trials_pts))
        ]
        ax_dist.scatter(
            trials_pts,
            [idx + j for j in jitter_offsets],
            color="#FFFFFF",
            edgecolor=COLORS["ink"],
            s=18,
            linewidth=0.7,
            zorder=4,
            label="Individual trial" if idx == 0 else None,
        )
        ax_dist.scatter(
            [entry["best_km"]],
            [idx],
            marker="D",
            color=COLORS["brute_force_fill"],
            edgecolor=COLORS["ink"],
            s=44,
            linewidth=0.8,
            zorder=5,
            label="Best trial" if idx == 0 else None,
        )
        annot_x = max(means[idx] + sds[idx], max(trials_pts)) + 260
        ax_dist.text(
            annot_x,
            idx,
            f"{means[idx]:,.1f} ± {sds[idx]:.1f} km\n(best {bests[idx]:,.1f})",
            va="center",
            ha="left",
            fontsize=8.2,
            color=COLORS["ink"],
        )

    ax_dist.set_yticks(y_pos)
    ax_dist.set_yticklabels(labels, fontweight="bold")
    ax_dist.invert_yaxis()
    ax_dist.set_xlim(0, max(e["worst_km"] for e in entries) * 1.45)
    ax_dist.set_xlabel("Total Closed-Tour Distance (km)")
    ax_dist.set_title(
        f"A. 27-City Solution Quality (n = {comp['trials']} seeded trials)"
    )
    ax_dist.grid(
        axis="x", color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0
    )
    ax_dist.spines["top"].set_visible(False)
    ax_dist.spines["right"].set_visible(False)
    ax_dist.legend(loc="upper right", fontsize=8.2)

    # Panel B: Runtime vs Mean Quality trade-off across all 5 AI solvers + Random
    markers = ["o", "s", "^", "D", "P", "X"]
    annot_positions = {
        "nearest_neighbor": (0.04, 4850, "left"),
        "hill_climbing": (0.65, 3950, "center"),
        "local_beam": (24.0, 2480, "center"),
        "simulated_annealing": (11.5, 5350, "center"),
        "genetic_algorithm": (95.0, 4250, "center"),
        "random_baseline": (0.045, 7650, "left"),
    }
    for idx, key in enumerate(order_keys):
        entry = entries[idx]
        runtime = max(entry["runtime_ms"], 0.009)
        ax_pareto.scatter(
            [runtime],
            [entry["mean_km"]],
            color=palette[idx],
            marker=markers[idx],
            s=120,
            edgecolor=COLORS["ink"],
            linewidth=0.9,
            zorder=4,
        )
        ax_pareto.errorbar(
            [runtime],
            [entry["mean_km"]],
            yerr=[entry["sd_km"]],
            fmt="none",
            ecolor=palette[idx],
            elinewidth=1.4,
            capsize=4,
            zorder=3,
        )
        tx, ty, ha = annot_positions[key]
        suffix = (
            f" (-{entry['mean_improvement_vs_random_pct']:.1f}%)"
            if key != "random_baseline"
            else " (baseline)"
        )
        ax_pareto.annotate(
            f"{labels[idx]}\n{runtime:.2f} ms{suffix}",
            xy=(runtime, entry["mean_km"]),
            xytext=(tx, ty),
            ha=ha,
            va="center",
            fontsize=8.1,
            color=COLORS["ink"],
            bbox={
                "boxstyle": "round,pad=0.22",
                "facecolor": "#FFFFFF",
                "edgecolor": "#E2E8F0",
                "alpha": 0.92,
            },
            arrowprops={"arrowstyle": "->", "color": "#64748B", "lw": 0.9},
        )

    ax_pareto.set_xscale("log")
    ax_pareto.set_xlim(0.005, 450.0)
    ax_pareto.set_ylim(2100, max(means) * 1.16)
    ax_pareto.set_xlabel("Mean Execution Time per Tour (ms, log10 scale)")
    ax_pareto.set_ylabel("Mean Closed-Tour Distance (km)")
    ax_pareto.set_title("B. Speed–Accuracy Pareto Frontier (27 Governorates)")
    ax_pareto.grid(
        True, which="both", color=COLORS["grid"], linestyle="--", linewidth=0.6
    )
    ax_pareto.spines["top"].set_visible(False)
    ax_pareto.spines["right"].set_visible(False)

    fig.suptitle(
        "Tour of Egypt (27 Governorates, Home: Cairo): Solver Comparison & Runtime Efficiency",
        fontsize=13,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_fig2_convergence(comp: dict[str, Any], out_path: Path) -> None:
    """Plot Figure 2: convergence curves for GA, SA, and 2-Opt Hill Climbing."""
    _configure_matplotlib()
    fig, ax = plt.subplots(figsize=(9.6, 5.2), layout="constrained", dpi=300)

    solvers = comp["solvers"]
    iterative_styles = [
        (
            "genetic_algorithm",
            "Genetic Algorithm (Best)",
            COLORS["genetic_algorithm"],
            "-",
            "o",
        ),
        (
            "simulated_annealing",
            "Simulated Annealing (Best)",
            COLORS["simulated_annealing"],
            "--",
            "s",
        ),
        (
            "hill_climbing",
            "2-Opt Hill Climbing (Best)",
            COLORS["hill_climbing"],
            "-.",
            "^",
        ),
        (
            "local_beam",
            "Local Beam Search (k=6)",
            COLORS["local_beam"],
            (0, (3, 1, 1, 1)),
            "D",
        ),
    ]

    for key, label, color, ls, marker in iterative_styles:
        pts = solvers[key]["convergence"]
        xs = [p["progress_pct"] for p in pts]
        ys = [p["distance_km"] for p in pts]
        ax.plot(
            xs,
            ys,
            color=color,
            linestyle=ls,
            marker=marker,
            markersize=4.5,
            markevery=max(1, len(xs) // 8),
            linewidth=2.2,
            label=f"{label} -> {ys[-1]:,.1f} km",
            zorder=4,
        )

    nn_km = solvers["nearest_neighbor"]["best_km"]
    ax.axhline(
        nn_km,
        color=COLORS["nearest_neighbor"],
        linestyle=":",
        linewidth=2.1,
        label=f"Nearest Neighbor (1-pass constructive) -> {nn_km:,.1f} km",
        zorder=3,
    )

    rand_mean = comp["random_baseline"]["mean_km"]
    ax.axhline(
        rand_mean,
        color=COLORS["random_baseline"],
        linestyle=(0, (5, 3)),
        linewidth=1.6,
        alpha=0.85,
        label=f"Random Baseline Mean (n = {comp['random_baseline']['count']}) -> {rand_mean:,.1f} km",
        zorder=2,
    )

    ax.annotate(
        f"GA Final: {solvers['genetic_algorithm']['best_km']:,.1f} km",
        xy=(100.0, solvers["genetic_algorithm"]["best_km"]),
        xytext=(76.0, solvers["genetic_algorithm"]["best_km"] - 650),
        fontsize=8.8,
        fontweight="bold",
        color=COLORS["genetic_algorithm"],
        arrowprops={
            "arrowstyle": "->",
            "color": COLORS["genetic_algorithm"],
            "lw": 1.1,
        },
    )

    ax.set_xlim(-2, 104)
    ax.set_ylim(2400, max(rand_mean * 1.06, 13800))
    ax.set_xlabel("Optimization Progress (% of Budget)")
    ax.set_ylabel("Best Closed-Tour Distance Found (km)")
    ax.set_title(
        "Figure 2. Multi-Solver Convergence Trajectories on 27 Egyptian Governorates (Home: Cairo)"
    )
    ax.grid(True, color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", fontsize=8.6)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_fig3_brute_force(
    bf_results: list[dict[str, Any]],
    astar_scaling: list[dict[str, Any]],
    ga_27_runtime_ms: float,
    out_path: Path,
) -> None:
    """Plot Figure 3: exact Brute Force optimality gaps (N = 8..10) and A* MST pruning."""
    _configure_matplotlib()
    fig, (ax_gap, ax_scale) = plt.subplots(
        1, 2, figsize=(12.8, 5.2), layout="constrained", dpi=300
    )

    ns = [entry["city_count"] for entry in bf_results]
    x_positions = list(range(len(ns)))
    bar_series = [
        ("brute_force", "Exact (BF / A*)", COLORS["brute_force"], ""),
        ("genetic_algorithm", "Genetic Algorithm", COLORS["genetic_algorithm"], "//"),
        (
            "simulated_annealing",
            "Simulated Annealing",
            COLORS["simulated_annealing"],
            "..",
        ),
        ("hill_climbing", "2-Opt Hill Climbing", COLORS["hill_climbing"], "xx"),
        ("local_beam", "Local Beam Search", COLORS["local_beam"], "++"),
        ("nearest_neighbor", "Nearest Neighbor", COLORS["nearest_neighbor"], "\\\\"),
    ]
    width = 0.132
    offsets = [(i - 2.5) * width for i in range(len(bar_series))]

    max_dist = 0.0
    for s_idx, (key, label, color, hatch) in enumerate(bar_series):
        vals = []
        gaps = []
        for entry in bf_results:
            if key == "brute_force":
                vals.append(entry["optimal_km"])
                gaps.append(0.0)
            else:
                vals.append(entry["solvers"][key]["distance_km"])
                gaps.append(entry["solvers"][key]["optimality_gap_pct"])
        max_dist = max(max_dist, max(vals))
        xs = [x + offsets[s_idx] for x in x_positions]
        ax_gap.bar(
            xs,
            vals,
            width=width * 0.92,
            color=color,
            hatch=hatch,
            edgecolor=COLORS["ink"],
            linewidth=0.6,
            alpha=0.88,
            label=label,
            zorder=3,
        )
        for x_val, y_val, gap in zip(xs, vals, gaps, strict=True):
            tag = "Opt" if key == "brute_force" else f"+{gap:.1f}%"
            ax_gap.text(
                x_val,
                y_val + 45,
                tag,
                ha="center",
                va="bottom",
                fontsize=7.0,
                rotation=90 if key != "brute_force" else 0,
                fontweight="bold" if gap == 0.0 else "normal",
                color=COLORS["ink"],
            )

    ax_gap.set_xticks(x_positions)
    ax_gap.set_xticklabels(
        [
            f"N = {n} cities\n({e['unique_cycles_evaluated']:,} cycles)"
            for n, e in zip(ns, bf_results, strict=True)
        ]
    )
    ax_gap.set_ylim(0, max_dist * 1.24)
    ax_gap.set_ylabel("Closed-Tour Distance (km)")
    ax_gap.set_title("A. Exact Optimal vs. AI Solvers (N = 8, 9, 10)")
    ax_gap.grid(axis="y", color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0)
    ax_gap.spines["top"].set_visible(False)
    ax_gap.spines["right"].set_visible(False)
    ax_gap.legend(loc="upper left", fontsize=8.0, ncol=2)

    # Panel B: Combinatorial explosion of (N-1)!/2 cycles vs runtime
    n_curve = list(range(3, 14))
    cycles_curve = [math.factorial(n - 1) // 2 for n in n_curve]
    bf_ns = [entry["city_count"] for entry in bf_results]
    bf_cycles = [entry["unique_cycles_evaluated"] for entry in bf_results]
    bf_runtimes = [entry["runtime_ms"] for entry in bf_results]

    ax_scale.semilogy(
        n_curve,
        cycles_curve,
        color=COLORS["muted"],
        linestyle="--",
        linewidth=1.8,
        label="Unique symmetric cycles (N−1)!/2",
        zorder=2,
    )
    ax_scale.semilogy(
        bf_ns,
        bf_cycles,
        color=COLORS["brute_force"],
        marker="o",
        markersize=7,
        linewidth=2.2,
        label="Measured Brute Force cycles (N = 8–10)",
        zorder=4,
    )

    astar_ns = [entry["city_count"] for entry in astar_scaling]
    astar_nodes = [entry["nodes_expanded"] for entry in astar_scaling]
    ax_scale.semilogy(
        astar_ns,
        astar_nodes,
        color=COLORS["astar_mst"],
        marker="D",
        markersize=6.5,
        linewidth=2.2,
        label="A* (Prim MST) nodes expanded (N = 8–12)",
        zorder=5,
    )

    for n_val, cyc, rt in zip(bf_ns, bf_cycles, bf_runtimes, strict=True):
        ax_scale.annotate(
            f"BF N={n_val}: {cyc:,}\n({rt:.1f} ms)",
            xy=(n_val, cyc),
            xytext=(n_val - 2.2, cyc * 4.2),
            fontsize=7.6,
            color=COLORS["ink"],
            arrowprops={"arrowstyle": "->", "color": COLORS["brute_force"], "lw": 0.9},
        )

    n10_astar = next(e for e in astar_scaling if e["city_count"] == 10)
    n12_astar = next(e for e in astar_scaling if e["city_count"] == 12)
    ax_scale.annotate(
        f"A* N=10: {n10_astar['nodes_expanded']:,} nodes\n({n10_astar['pruning_ratio_vs_cycles']:.0f}x pruned)",
        xy=(10, n10_astar["nodes_expanded"]),
        xytext=(5.8, 22.0),
        fontsize=7.6,
        fontweight="bold",
        color=COLORS["astar_mst"],
        arrowprops={"arrowstyle": "->", "color": COLORS["astar_mst"], "lw": 0.9},
    )
    ax_scale.annotate(
        f"A* N=12: {n12_astar['nodes_expanded']:,}\n({n12_astar['runtime_ms']:.1f} ms)",
        xy=(12, n12_astar["nodes_expanded"]),
        xytext=(10.2, 65.0),
        fontsize=7.6,
        fontweight="bold",
        color=COLORS["astar_mst"],
        arrowprops={"arrowstyle": "->", "color": COLORS["astar_mst"], "lw": 0.9},
    )

    n27_cycles = math.factorial(26) // 2
    ax_scale.text(
        0.03,
        0.95,
        f"At N = 27: 26!/2 ≈ {n27_cycles:.2e} cycles\n(Exact intractable; GA runs in {ga_27_runtime_ms:.1f} ms)",
        transform=ax_scale.transAxes,
        fontsize=8.0,
        verticalalignment="top",
        bbox={
            "boxstyle": "round,pad=0.35",
            "facecolor": "#F8FAFC",
            "edgecolor": "#CBD5E1",
        },
    )

    ax_scale.set_xlim(2.8, 13.4)
    ax_scale.set_xlabel("Number of Governorates (N)")
    ax_scale.set_ylabel("States / Cycles Evaluated (log10 scale)")
    ax_scale.set_title("B. Factorial Scaling & A* MST Pruning (N = 8–12)")
    ax_scale.xaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax_scale.grid(
        True, which="both", color=COLORS["grid"], linestyle="--", linewidth=0.6
    )
    ax_scale.spines["top"].set_visible(False)
    ax_scale.spines["right"].set_visible(False)
    ax_scale.legend(loc="lower right", fontsize=7.6)

    fig.suptitle(
        "Exact Optimality Verification: Brute Force vs. A* (MST Heuristic) & Heuristic Gaps",
        fontsize=13,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def run_all_benchmarks(
    csv_path: Path = DEFAULT_CSV_PATH,
    json_path: Path = DEFAULT_JSON_PATH,
    figures_dir: Path = DEFAULT_FIGURES_DIR,
    seed: int = 311,
    trials: int = 10,
    random_tour_count: int = 10,
) -> dict[str, Any]:
    """Execute all Tour of Egypt benchmarks, save JSON results, and render 300 DPI figures."""
    governorates = load_governorates_from_csv(csv_path)
    start_index = next(
        (idx for idx, g in enumerate(governorates) if g.id == "cairo"),
        0,
    )
    matrix = build_distance_matrix(governorates)

    generated_tours = _compute_generated_tours(
        cities=governorates,
        matrix=matrix,
        start_index=start_index,
        count=random_tour_count,
        seed=seed,
    )
    algorithm_comparison_27 = _compute_algorithm_comparison_27(
        cities=governorates,
        matrix=matrix,
        start_index=start_index,
        trials=trials,
        seed=seed,
    )
    brute_force_comparison = _compute_brute_force_comparison(
        cities=governorates,
        seed=seed,
    )
    astar_scaling = _compute_astar_scaling(cities=governorates)
    order_sensitivity_example = _compute_order_sensitivity(governorates)

    results: dict[str, Any] = {
        "metadata": {
            "author": "Nader Fayed (24-101422)",
            "team": "Team 13 - Egypt University of Informatics (EUI)",
            "course": "C-AI 311 Introduction to Artificial Intelligence",
            "members": [
                "Nader Fayed (24-101422)",
                "Jannah Refay (24-200139)",
                "Mariam Hussien (24-101023)",
                "Seif Ahmed Ahmed (23-101052)",
                "Abdullah Yasser (24-101426)",
                "Abdullah Mohammed Mohammed (24-101386)",
            ],
            "dataset_path": str(csv_path.relative_to(REPO_ROOT))
            if csv_path.is_relative_to(REPO_ROOT)
            else str(csv_path),
            "governorate_count": len(governorates),
            "start_id": governorates[start_index].id,
            "seed": seed,
            "earth_radius_km": 6371.0,
        },
        "generated_tours": generated_tours,
        "algorithm_comparison_27": algorithm_comparison_27,
        "brute_force_comparison": brute_force_comparison,
        "astar_scaling": astar_scaling,
        "order_sensitivity_example": order_sensitivity_example,
    }

    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    _plot_fig1_algorithm_comparison(
        algorithm_comparison_27,
        figures_dir / "fig1_algorithm_comparison_27.png",
    )
    _plot_fig2_convergence(
        algorithm_comparison_27,
        figures_dir / "fig2_convergence_curves_27.png",
    )
    _plot_fig3_brute_force(
        brute_force_comparison,
        astar_scaling,
        algorithm_comparison_27["solvers"]["genetic_algorithm"]["runtime_ms"],
        figures_dir / "fig3_brute_force_optimality_8_9_10.png",
    )

    return results


if __name__ == "__main__":
    summary = run_all_benchmarks()
    comp = summary["algorithm_comparison_27"]
    print(f"Saved {DEFAULT_JSON_PATH}")
    print(
        f"Generated {summary['generated_tours']['count']} random tours: "
        f"shortest={summary['generated_tours']['shortest_km']} km, "
        f"mean={summary['generated_tours']['mean_km']} km, "
        f"GA best={summary['generated_tours']['ga_best_km']} km"
    )
    for v in comp["solvers"].values():
        print(
            f"  {v['label']}: best={v['best_km']} km, mean={v['mean_km']} +/- {v['sd_km']} km, "
            f"runtime={v['runtime_ms']} ms"
        )
    for bf in summary["brute_force_comparison"]:
        print(
            f"  Brute Force N={bf['city_count']} ({bf['unique_cycles_evaluated']} cycles): "
            f"optimal={bf['optimal_km']} km in {bf['runtime_ms']} ms"
        )
