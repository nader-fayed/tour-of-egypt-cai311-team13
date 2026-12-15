"""Reproducible local-search, memetic GA, scaling ablations, and statistics for Tour of Egypt.

Runs matched-seed ablation trials (seed = 311 + 17 * idx) without modifying any
production solver or benchmark_results.json, computes Friedman and Holm-corrected
paired Wilcoxon signed-rank tests with 95% bootstrap confidence intervals, and
renders 300 DPI scientific figures fig8 through fig10.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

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
from app.solvers.base import SolverResult, two_opt_delta, validate_solver_inputs
from app.solvers.genetic_algorithm import (
    _eval_chrom,
    _mutate_chrom,
    _order_crossover,
    _tournament_select,
    solve_genetic_algorithm,
)
from app.solvers.hill_climbing import solve_hill_climbing_2opt
from app.solvers.local_beam import solve_local_beam_search
from app.solvers.nearest_neighbor import solve_nearest_neighbor
from app.solvers.random_sampler import generate_random_tours
from app.solvers.simulated_annealing import (
    _estimate_initial_temp,
    solve_simulated_annealing,
)

DEFAULT_CSV_PATH = REPO_ROOT / "data" / "egypt_governorates.csv"
DEFAULT_JSON_PATH = REPO_ROOT / "docs" / "report" / "ablation_results.json"
DEFAULT_FIGURES_DIR = REPO_ROOT / "docs" / "report" / "figures"

# Journal-safe qualitative palette matching scripts/run_benchmarks.py (zero purple/violet).
COLORS = {
    "two_opt_hc": "#0284C7",
    "two_opt_hc_1": "#38BDF8",
    "local_beam": "#4D7C0F",
    "local_beam_stoch": "#65A30D",
    "sa": "#EA580C",
    "sa_pure": "#F97316",
    "ga": "#D97706",
    "ga_pure": "#F59E0B",
    "swap_8": "#B91C1C",
    "swap_1": "#DC2626",
    "nn": "#0D9488",
    "optimal": "#059669",
    "muted": "#64748B",
    "ink": "#0F172A",
    "grid": "#E2E8F0",
}

SCALING_ORDER_IDS: tuple[str, ...] = (
    # First 10 match BRUTE_FORCE_SUBSET_IDS from scripts/run_benchmarks.py.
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
    # Next 5 add Delta and Canal capitals (N = 15).
    "ismailia",
    "damietta",
    "dakahlia",
    "gharbia",
    "sharqia",
    # Next 5 add remaining Delta and Middle Egypt hubs (N = 20).
    "qalyubia",
    "monufia",
    "beheira",
    "kafr_el_sheikh",
    "beni_suef",
)


def _solve_swap_hill_climbing(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    restarts: int = 1,
    max_evaluations: int = 25000,
) -> SolverResult:
    """Steepest-descent 2-city position-swap Hill Climbing under matching eval budget."""
    n = validate_solver_inputs(matrix, start_index)
    t0 = time.perf_counter()
    rng = random.Random(seed)
    others = [i for i in range(n) if i != start_index]

    best_order: list[int] | None = None
    best_km = float("inf")
    evaluations = 0

    for _ in range(restarts):
        if evaluations >= max_evaluations and best_order is not None:
            break
        perm = list(others)
        rng.shuffle(perm)
        route = [start_index, *perm]
        current_km = evaluate_tour_km(route, matrix)
        evaluations += 1

        if current_km < best_km:
            best_km = current_km
            best_order = list(route)

        improved = True
        while improved:
            improved = False
            best_swap_km = current_km - 1e-9
            best_i = -1
            best_j = -1

            for i in range(1, n - 1):
                for j in range(i + 1, n):
                    if evaluations >= max_evaluations:
                        break
                    evaluations += 1
                    route[i], route[j] = route[j], route[i]
                    cand_km = evaluate_tour_km(route, matrix)
                    route[i], route[j] = route[j], route[i]
                    if cand_km < best_swap_km:
                        best_swap_km = cand_km
                        best_i = i
                        best_j = j
                if evaluations >= max_evaluations:
                    break

            if best_i != -1:
                route[best_i], route[best_j] = route[best_j], route[best_i]
                current_km = best_swap_km
                improved = True
                if current_km < best_km:
                    best_km = current_km
                    best_order = list(route)

    assert best_order is not None
    final_km = evaluate_tour_km(best_order, matrix)
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return SolverResult(
        algorithm=f"swap_hc_{restarts}",
        order=best_order,
        distance_km=final_km,
        runtime_ms=runtime_ms,
        convergence=[],
        evaluations=evaluations,
    )


def _solve_sa_pure(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    cooling_rate: float = 0.995,
    steps: int = 4500,
) -> SolverResult:
    """Simulated Annealing with identical setup and schedule but without final 2-opt polish."""
    n = validate_solver_inputs(matrix, start_index)
    t0 = time.perf_counter()
    rng = random.Random(seed)
    others = [i for i in range(n) if i != start_index]
    rng.shuffle(others)

    current = [start_index, *others]
    current_km = evaluate_tour_km(current, matrix)
    best_order = list(current)
    best_km = current_km
    temp = _estimate_initial_temp(matrix)
    evaluations = 1

    for _step in range(1, steps + 1):
        if n >= 4:
            i = rng.randrange(1, n - 1)
            j = rng.randrange(i + 1, n)
            if i == 1 and j == n - 1:
                if rng.random() < 0.5:
                    j -= 1
                else:
                    i += 1
            delta = two_opt_delta(current, i, j, matrix)
            evaluations += 1
            if delta <= 0.0 or rng.random() < math.exp(-delta / max(temp, 1e-12)):
                current[i : j + 1] = reversed(current[i : j + 1])
                current_km += delta
                if current_km < best_km - 1e-9:
                    best_km = current_km
                    best_order = list(current)
        temp *= cooling_rate

    final_km = evaluate_tour_km(best_order, matrix)
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return SolverResult(
        algorithm="sa_pure",
        order=best_order,
        distance_km=final_km,
        runtime_ms=runtime_ms,
        convergence=[],
        evaluations=evaluations,
    )


def _solve_ga_pure(
    matrix: Sequence[Sequence[float]],
    start_index: int = 0,
    seed: int | None = None,
    population_size: int = 80,
    generations: int = 160,
    mutation_rate: float = 0.15,
    elite_size: int = 4,
) -> SolverResult:
    """Pure Genetic Algorithm (NN seed + OX1 + inversion/swap) with zero 2-opt polish passes."""
    n = validate_solver_inputs(matrix, start_index)
    t0 = time.perf_counter()
    rng = random.Random(seed)
    start_row = matrix[start_index]
    others = [i for i in range(n) if i != start_index]
    elite_count = max(1, min(elite_size, population_size - 1))

    nn_res = solve_nearest_neighbor(matrix, start_index=start_index, seed=seed)
    nn_chrom = nn_res.order[1:]
    population: list[list[int]] = [list(nn_chrom)]
    perturbed_seeds = min(3, max(0, population_size // 16))
    for _ in range(perturbed_seeds):
        variant = list(nn_chrom)
        _mutate_chrom(variant, rng, mutation_rate=1.0)
        population.append(variant)

    while len(population) < population_size:
        perm = list(others)
        rng.shuffle(perm)
        population.append(perm)

    fitness = [_eval_chrom(c, start_row, matrix) for c in population]
    evaluations = len(population)
    best_idx = min(range(population_size), key=lambda idx: fitness[idx])
    best_chrom = list(population[best_idx])
    best_km = fitness[best_idx]

    for _gen in range(1, generations + 1):
        ranked_indices = sorted(range(population_size), key=lambda idx: fitness[idx])
        next_population: list[list[int]] = [
            list(population[ranked_indices[i]]) for i in range(elite_count)
        ]
        next_fitness: list[float] = [
            fitness[ranked_indices[i]] for i in range(elite_count)
        ]

        while len(next_population) < population_size:
            p1 = _tournament_select(population, fitness, rng, k=4)
            p2 = _tournament_select(population, fitness, rng, k=4)
            child = _order_crossover(p1, p2, rng, n)
            _mutate_chrom(child, rng, mutation_rate)
            fit = _eval_chrom(child, start_row, matrix)
            evaluations += 1
            next_population.append(child)
            next_fitness.append(fit)

        population = next_population
        fitness = next_fitness
        gen_best_idx = min(range(population_size), key=lambda idx: fitness[idx])
        if fitness[gen_best_idx] < best_km:
            best_km = fitness[gen_best_idx]
            best_chrom = list(population[gen_best_idx])

    final_order = [start_index, *best_chrom]
    final_km = evaluate_tour_km(final_order, matrix)
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return SolverResult(
        algorithm="ga_pure",
        order=final_order,
        distance_km=final_km,
        runtime_ms=runtime_ms,
        convergence=[],
        evaluations=evaluations,
    )


def _rank_with_ties(values: Sequence[float]) -> tuple[list[float], list[int]]:
    """Assign average 1-based ranks and return tie-group sizes."""
    indexed = sorted(enumerate(values), key=lambda kv: kv[1])
    ranks = [0.0] * len(values)
    tie_sizes: list[int] = []
    pos = 0
    while pos < len(indexed):
        end = pos + 1
        while end < len(indexed) and abs(indexed[end][1] - indexed[pos][1]) <= 1e-12:
            end += 1
        avg_rank = (pos + 1 + end) / 2.0
        for k in range(pos, end):
            ranks[indexed[k][0]] = avg_rank
        if end - pos > 1:
            tie_sizes.append(end - pos)
        pos = end
    return ranks, tie_sizes


def _chi2_sf(x: float, df: int) -> float:
    """Compute exact chi-square upper tail P(Chi2_df >= x) via incomplete gamma Q(df/2, x/2)."""
    if x <= 0.0:
        return 1.0
    a = df / 2.0
    z = x / 2.0
    if z < a + 1.0:
        # Power series for lower incomplete gamma P(a, z), then 1 - P.
        ap = a
        term = 1.0 / a
        summ = term
        for _ in range(400):
            ap += 1.0
            term *= z / ap
            summ += term
            if abs(term) < abs(summ) * 1e-15:
                break
        log_gamma = math.lgamma(a)
        p_val = summ * math.exp(-z + a * math.log(z) - log_gamma)
        return max(0.0, min(1.0, 1.0 - p_val))
    # Lentz continued fraction for upper incomplete gamma Q(a, z).
    tiny = 1e-300
    b = z + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / max(b, tiny)
    h = d
    for i in range(1, 400):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    log_gamma = math.lgamma(a)
    q_val = math.exp(-z + a * math.log(z) - log_gamma) * h
    return max(0.0, min(1.0, q_val))


def _friedman_test(blocks: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Run Friedman rank-sum test across k matched treatments over n seeded blocks."""
    n = len(blocks)
    k = len(blocks[0])
    rank_sums = [0.0] * k
    tie_correction_sum = 0.0
    for row in blocks:
        ranks, ties = _rank_with_ties(row)
        for j in range(k):
            rank_sums[j] += ranks[j]
        tie_correction_sum += sum(t**3 - t for t in ties)

    mean_ranks = [r / n for r in rank_sums]
    s_stat = sum((r - (n * (k + 1) / 2.0)) ** 2 for r in rank_sums)
    denom = n * k * (k + 1) - (tie_correction_sum / (k - 1))
    chi2 = (12.0 * s_stat / denom) if denom > 0 else 0.0
    df = k - 1
    p_val = _chi2_sf(chi2, df)
    kendall_w = chi2 / (n * (k - 1)) if n > 0 and k > 1 else 0.0
    return {
        "n_blocks": n,
        "k_methods": k,
        "df": df,
        "chi2": round(chi2, 4),
        "p_value": p_val,
        "kendall_w": round(kendall_w, 4),
        "mean_ranks": [round(r, 4) for r in mean_ranks],
    }


def _wilcoxon_signed_rank(x: Sequence[float], y: Sequence[float]) -> dict[str, Any]:
    """Paired two-sided Wilcoxon signed-rank test with tie correction and rank-biserial r."""
    diffs = [xi - yi for xi, yi in zip(x, y, strict=True)]
    nonzero = [d for d in diffs if abs(d) > 1e-12]
    m = len(nonzero)
    if m == 0:
        return {
            "n_total": len(diffs),
            "n_nonzero": 0,
            "W_plus": 0.0,
            "W_minus": 0.0,
            "W": 0.0,
            "z": 0.0,
            "p_value": 1.0,
            "rank_biserial": 0.0,
        }

    abs_vals = [abs(d) for d in nonzero]
    ranks, ties = _rank_with_ties(abs_vals)
    w_plus = sum(r for d, r in zip(nonzero, ranks, strict=True) if d > 0.0)
    w_minus = sum(r for d, r in zip(nonzero, ranks, strict=True) if d < 0.0)
    w_stat = min(w_plus, w_minus)

    mean_w = m * (m + 1) / 4.0
    tie_term = sum(t**3 - t for t in ties)
    var_w = (m * (m + 1) * (2 * m + 1) - 0.5 * tie_term) / 24.0
    if var_w <= 0.0:
        z_stat = 0.0
        p_val = 1.0
    else:
        sd_w = math.sqrt(var_w)
        # Continuity-corrected z away from mean toward zero.
        diff_w = abs(w_stat - mean_w)
        z_stat = -max(0.0, diff_w - 0.5) / sd_w
        if w_plus > w_minus:
            z_stat = -z_stat
        p_val = math.erfc(abs(z_stat) / math.sqrt(2.0))

    total_rank_sum = m * (m + 1) / 2.0
    rank_biserial = (w_plus - w_minus) / total_rank_sum
    return {
        "n_total": len(diffs),
        "n_nonzero": m,
        "W_plus": round(w_plus, 2),
        "W_minus": round(w_minus, 2),
        "W": round(w_stat, 2),
        "z": round(z_stat, 4),
        "p_value": p_val,
        "rank_biserial": round(rank_biserial, 4),
    }


def _bootstrap_ci(
    values: Sequence[float],
    n_boot: int = 5000,
    seed: int = 311,
) -> tuple[float, float]:
    """Compute 95% percentile bootstrap CI of the sample mean."""
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def _summarize_trials(results: Sequence[SolverResult], label: str) -> dict[str, Any]:
    dists = [r.distance_km for r in results]
    rts = [r.runtime_ms for r in results]
    evals = [r.evaluations for r in results]
    q25, med, q75 = np.percentile(dists, [25.0, 50.0, 75.0])
    ci_lo, ci_hi = _bootstrap_ci(dists)
    return {
        "label": label,
        "n": len(dists),
        "best_km": round(min(dists), 4),
        "mean_km": round(statistics.mean(dists), 4),
        "sd_km": round(statistics.stdev(dists), 4) if len(dists) > 1 else 0.0,
        "ci95_low_km": round(ci_lo, 4),
        "ci95_high_km": round(ci_hi, 4),
        "median_km": round(float(med), 4),
        "q25_km": round(float(q25), 4),
        "q75_km": round(float(q75), 4),
        "iqr_km": round(float(q75 - q25), 4),
        "worst_km": round(max(dists), 4),
        "mean_runtime_ms": round(statistics.mean(rts), 4),
        "sd_runtime_ms": round(statistics.stdev(rts), 4) if len(rts) > 1 else 0.0,
        "mean_evaluations": round(statistics.mean(evals), 2),
        "trial_distances_km": [round(d, 4) for d in dists],
    }


def _configure_matplotlib() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "axes.labelcolor": COLORS["ink"],
            "axes.titlecolor": COLORS["ink"],
            "xtick.color": "#475569",
            "ytick.color": "#475569",
            "text.color": COLORS["ink"],
            "font.family": "DejaVu Sans",
            "font.size": 9.8,
            "axes.titlesize": 11.2,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.8,
            "legend.frameon": True,
            "legend.facecolor": "#FFFFFF",
            "legend.edgecolor": "#E2E8F0",
            "savefig.facecolor": "#FFFFFF",
            "savefig.dpi": 300,
        }
    )


def _plot_fig8_local_search(
    ls_summary: dict[str, Any],
    out_path: Path,
) -> None:
    _configure_matplotlib()
    fig, (ax_bar, ax_zoom) = plt.subplots(
        1, 2, figsize=(12.8, 5.2), layout="constrained", dpi=300
    )

    order = [
        ("local_beam_det", "Local Beam (k=6, det.)", COLORS["local_beam"]),
        ("local_beam_stoch", "Stochastic Beam (k=6)", COLORS["local_beam_stoch"]),
        ("two_opt_hc_8restarts", "2-Opt HC (8 restarts)", COLORS["two_opt_hc"]),
        ("sa_with_polish", "Simulated Annealing (+2-opt)", COLORS["sa"]),
        ("two_opt_hc_1start", "2-Opt HC (1 start)", COLORS["two_opt_hc_1"]),
        ("sa_pure", "Pure SA (no polish)", COLORS["sa_pure"]),
        ("swap_hc_8restarts", "Swap HC (8 restarts)", COLORS["swap_8"]),
        ("swap_hc_1start", "Swap HC (1 start)", COLORS["swap_1"]),
    ]

    entries = [ls_summary[k] for k, _, _ in order]
    labels = [lbl for _, lbl, _ in order]
    colors = [col for _, _, col in order]
    means = [e["mean_km"] for e in entries]
    err_low = [e["mean_km"] - e["ci95_low_km"] for e in entries]
    err_high = [e["ci95_high_km"] - e["mean_km"] for e in entries]
    ys = list(range(len(order)))

    ax_bar.barh(
        ys,
        means,
        xerr=[err_low, err_high],
        height=0.56,
        color=colors,
        alpha=0.84,
        edgecolor=COLORS["ink"],
        linewidth=0.65,
        error_kw={"ecolor": COLORS["ink"], "elinewidth": 1.3, "capsize": 4},
        zorder=2,
    )
    for idx, e in enumerate(entries):
        pts = e["trial_distances_km"]
        offsets = [(i - (len(pts) - 1) / 2.0) * 0.008 for i in range(len(pts))]
        ax_bar.scatter(
            pts,
            [idx + off for off in offsets],
            color="#FFFFFF",
            edgecolor=COLORS["ink"],
            s=14,
            linewidth=0.6,
            alpha=0.85,
            zorder=4,
            label="Individual trial (n = 30)" if idx == 0 else None,
        )
        text_x = max(e["worst_km"], e["ci95_high_km"]) + 160
        ax_bar.text(
            text_x,
            idx,
            f"{e['mean_km']:,.1f} km [95% CI {e['ci95_low_km']:,.0f}-{e['ci95_high_km']:,.0f}]",
            va="center",
            ha="left",
            fontsize=8.0,
            color=COLORS["ink"],
        )

    ax_bar.set_yticks(ys)
    ax_bar.set_yticklabels(labels, fontweight="bold")
    ax_bar.invert_yaxis()
    ax_bar.set_xlim(0, max(e["worst_km"] for e in entries) * 1.46)
    ax_bar.set_xlabel("27-City Closed-Tour Distance (km, Mean +/- 95% Bootstrap CI)")
    ax_bar.set_title("A. Neighborhood & Restart Ablation (n = 30 Trials, N = 27)")
    ax_bar.grid(axis="x", color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0)
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.legend(loc="lower right", fontsize=8.0)

    # Panel B: Zoomed distribution on the 6 competitive local-search configurations (excl. Swap HC).
    comp_keys = [
        ("local_beam_det", "Beam\n(det.)", COLORS["local_beam"]),
        ("local_beam_stoch", "Beam\n(stoch.)", COLORS["local_beam_stoch"]),
        ("two_opt_hc_8restarts", "2-Opt HC\n(8x)", COLORS["two_opt_hc"]),
        ("sa_with_polish", "SA +\n2-Opt", COLORS["sa"]),
        ("two_opt_hc_1start", "2-Opt HC\n(1x)", COLORS["two_opt_hc_1"]),
        ("sa_pure", "Pure SA\n(no polish)", COLORS["sa_pure"]),
    ]
    comp_data = [ls_summary[k]["trial_distances_km"] for k, _, _ in comp_keys]
    bp = ax_zoom.boxplot(
        comp_data,
        positions=list(range(1, len(comp_keys) + 1)),
        widths=0.45,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": COLORS["ink"], "linewidth": 1.8},
        whiskerprops={"color": COLORS["ink"], "linewidth": 1.1},
        capprops={"color": COLORS["ink"], "linewidth": 1.1},
    )
    for idx, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(comp_keys[idx][2])
        patch.set_alpha(0.32)
        patch.set_edgecolor(comp_keys[idx][2])
        patch.set_linewidth(1.3)

    rng = np.random.default_rng(311)
    for idx, (vals, (_, _, col)) in enumerate(
        zip(comp_data, comp_keys, strict=True), start=1
    ):
        xs = idx + rng.uniform(-0.14, 0.14, size=len(vals))
        ax_zoom.scatter(
            xs,
            vals,
            color=col,
            edgecolor=COLORS["ink"],
            s=22,
            linewidth=0.55,
            alpha=0.88,
            zorder=4,
        )
        med = float(np.median(vals))
        ax_zoom.text(
            idx,
            max(vals) + 18,
            f"med {med:,.1f}",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
            color=COLORS["ink"],
        )

    ax_zoom.set_xticks(list(range(1, len(comp_keys) + 1)))
    ax_zoom.set_xticklabels(
        [lbl for _, lbl, _ in comp_keys], fontweight="bold", fontsize=8.4
    )
    all_comp = [v for sub in comp_data for v in sub]
    ax_zoom.set_ylim(min(all_comp) - 60, max(all_comp) + 120)
    ax_zoom.set_ylabel("Closed-Tour Distance (km)")
    ax_zoom.set_title("B. High-Resolution Zoom (Swap HC Means: 3,430–3,833 km)")
    ax_zoom.grid(
        axis="y", color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0
    )
    ax_zoom.spines["top"].set_visible(False)
    ax_zoom.spines["right"].set_visible(False)

    fig.suptitle(
        "Local Search Mechanism Ablation: Swap, 2-Opt HC, Local/Stochastic Beam, and Simulated Annealing",
        fontsize=12.2,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_fig9_ga_and_scaling(
    ga_ablation: dict[str, Any],
    ga_p_adj: float,
    scaling: list[dict[str, Any]],
    out_path: Path,
) -> None:
    _configure_matplotlib()
    fig, (ax_ga, ax_scale) = plt.subplots(
        1, 2, figsize=(12.8, 5.2), layout="constrained", dpi=300
    )

    pure_vals = ga_ablation["ga_pure"]["trial_distances_km"]
    mem_vals = ga_ablation["ga_memetic"]["trial_distances_km"]
    bp = ax_ga.boxplot(
        [pure_vals, mem_vals],
        positions=[1, 2],
        widths=0.44,
        patch_artist=True,
        showfliers=False,
        medianprops={"color": COLORS["ink"], "linewidth": 1.8},
    )
    box_colors = [COLORS["ga_pure"], COLORS["ga"]]
    for patch, col in zip(bp["boxes"], box_colors, strict=True):
        patch.set_facecolor(col)
        patch.set_alpha(0.35)
        patch.set_edgecolor(col)
        patch.set_linewidth(1.4)

    rng = np.random.default_rng(311)
    for pos, vals, col in zip([1, 2], [pure_vals, mem_vals], box_colors, strict=True):
        xs = pos + rng.uniform(-0.12, 0.12, size=len(vals))
        ax_ga.scatter(
            xs,
            vals,
            color=col,
            edgecolor=COLORS["ink"],
            s=26,
            linewidth=0.6,
            alpha=0.9,
            zorder=4,
        )
        # Draw paired slopes lightly? Keep clean mean label above each group.
        ax_ga.text(
            pos,
            min(vals) - 45,
            f"Mean {np.mean(vals):,.1f} km\nSD {np.std(vals, ddof=1):.1f} km",
            ha="center",
            va="top",
            fontsize=8.2,
            color=COLORS["ink"],
        )

    y_bracket = max(max(pure_vals), max(mem_vals)) + 55
    ax_ga.plot(
        [1, 1, 2, 2],
        [y_bracket - 25, y_bracket, y_bracket, y_bracket - 25],
        color=COLORS["ink"],
        lw=1.1,
    )
    diff_mean = float(np.mean(pure_vals) - np.mean(mem_vals))
    ax_ga.text(
        1.5,
        y_bracket + 18,
        f"-{diff_mean:,.1f} km improvement (Wilcoxon Holm p = {ga_p_adj:.2e})",
        ha="center",
        va="bottom",
        fontsize=8.3,
        fontweight="bold",
        color=COLORS["ink"],
    )

    ax_ga.set_xticks([1, 2])
    ax_ga.set_xticklabels(
        ["Pure OX1 GA\n(No 2-Opt Polish)", "Memetic GA\n(OX1 + 2-Opt Polish)"],
        fontweight="bold",
    )
    ax_ga.set_ylim(min(mem_vals) - 180, y_bracket + 110)
    ax_ga.set_ylabel("Closed-Tour Distance (km, N = 27)")
    ax_ga.set_title("A. Effect of Memetic 2-Opt Polish on GA (n = 30)")
    ax_ga.grid(axis="y", color=COLORS["grid"], linestyle="--", linewidth=0.7, zorder=0)
    ax_ga.spines["top"].set_visible(False)
    ax_ga.spines["right"].set_visible(False)

    # Panel B: Runtime scaling across N = 10, 15, 20, 27.
    ns = [entry["city_count"] for entry in scaling]
    series = [
        ("genetic_algorithm", "Memetic GA", COLORS["ga"], "-", "o"),
        ("simulated_annealing", "Simulated Annealing", COLORS["sa"], "--", "s"),
        (
            "local_beam",
            "Local Beam Search (k=6)",
            COLORS["local_beam"],
            (0, (3, 1, 1, 1)),
            "P",
        ),
        ("hill_climbing", "2-Opt Hill Climbing (8x)", COLORS["two_opt_hc"], "-.", "^"),
        ("nearest_neighbor", "Nearest Neighbor", COLORS["nn"], ":", "D"),
    ]
    for key, label, col, ls, mk in series:
        rts = [max(entry["solvers"][key]["mean_runtime_ms"], 0.01) for entry in scaling]
        ax_scale.semilogy(
            ns,
            rts,
            color=col,
            linestyle=ls,
            marker=mk,
            markersize=6.5,
            linewidth=2.1,
            label=label,
            zorder=4,
        )
        va_pos = "center"
        dy_mult = 1.0
        if key == "simulated_annealing":
            va_pos = "bottom"
            dy_mult = 1.15
        elif key == "local_beam":
            va_pos = "center"
            dy_mult = 1.0
        elif key == "hill_climbing":
            va_pos = "top"
            dy_mult = 0.85
        ax_scale.text(
            ns[-1] + 0.4,
            rts[-1] * dy_mult,
            f"{rts[-1]:.2f} ms",
            va=va_pos,
            ha="left",
            fontsize=8.0,
            fontweight="bold",
            color=col,
        )

    ax_scale.set_xticks(ns)
    ax_scale.set_xlim(9.0, 31.2)
    ax_scale.set_ylim(0.015, 340.0)
    ax_scale.set_xlabel("Number of Selected Governorates (N)")
    ax_scale.set_ylabel("Mean Execution Time per Tour (ms, log10 scale)")
    ax_scale.set_title("B. Empirical Runtime Scaling Across Subset Sizes (n = 10)")
    ax_scale.xaxis.set_major_locator(ticker.FixedLocator(ns))
    ax_scale.grid(
        True, which="both", color=COLORS["grid"], linestyle="--", linewidth=0.6
    )
    ax_scale.spines["top"].set_visible(False)
    ax_scale.spines["right"].set_visible(False)
    ax_scale.legend(loc="center left", bbox_to_anchor=(0.01, 0.72), fontsize=7.8)

    fig.suptitle(
        "Memetic Genetic Algorithm Ablation & City-Count Scaling Analysis",
        fontsize=12.5,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_fig10_mechanics(
    cities: Sequence[Governorate], matrix: Sequence[Sequence[float]], out_path: Path
) -> None:
    _configure_matplotlib()
    fig, (ax_geom, ax_metro) = plt.subplots(
        1, 2, figsize=(12.8, 5.2), layout="constrained", dpi=300
    )

    # Panel A: Schematic comparison of Swap vs 2-Opt. Use clean local Euclidean schematic panel showing top: Swap breaks 4 edges; bottom: 2-Opt uncrosses 2 edges.
    ax_geom.set_xlim(0, 10)
    ax_geom.set_ylim(0, 10)
    ax_geom.axis("off")
    ax_geom.set_title("A. Neighborhood Operators: 2-City Swap vs. 2-Opt Reversal")

    # Draw dividing line
    ax_geom.plot([0.3, 9.7], [5.0, 5.0], color="#CBD5E1", linestyle="--", linewidth=1.0)

    # Top half (y in [5.5, 9.5]): 2-Opt cleanly uncrosses (a,b) and (c,d) -> (a,c) and (b,d)
    ax_geom.text(
        0.4,
        9.3,
        "2-Opt Reversal: replaces 2 edges, reverses inner segment order[i..j]",
        fontsize=9.0,
        fontweight="bold",
        color=COLORS["two_opt_hc"],
    )
    left_nodes = {"A": (1.0, 7.9), "B": (3.2, 6.0), "C": (1.0, 6.0), "D": (3.2, 7.9)}
    # Crossed edges A-B and C-D
    ax_geom.plot([1.0, 3.2], [7.9, 6.0], color=COLORS["swap_8"], lw=2.3)
    ax_geom.plot([1.0, 3.2], [6.0, 7.9], color=COLORS["swap_8"], lw=2.3)
    # Dashed intact subtour from B to C
    ax_geom.plot(
        [3.2, 2.1, 1.0], [6.0, 5.45, 6.0], color=COLORS["muted"], lw=1.4, linestyle=":"
    )
    for lbl, (x, y) in left_nodes.items():
        ax_geom.scatter(
            [x], [y], s=140, color="#FFFFFF", edgecolor=COLORS["ink"], lw=1.3, zorder=5
        )
        ax_geom.text(
            x,
            y,
            lbl,
            ha="center",
            va="center",
            fontsize=8.5,
            fontweight="bold",
            zorder=6,
        )
    ax_geom.text(
        2.1,
        8.45,
        "Crossed edges (A-B, C-D)",
        ha="center",
        fontsize=8.0,
        color=COLORS["swap_8"],
    )

    ax_geom.annotate(
        "",
        xy=(5.6, 7.0),
        xytext=(4.2, 7.0),
        arrowprops={"arrowstyle": "->", "lw": 1.8, "color": COLORS["ink"]},
    )
    ax_geom.text(
        4.9,
        7.35,
        "O(1) delta\n4 lookups",
        ha="center",
        va="bottom",
        fontsize=7.8,
        color=COLORS["ink"],
    )

    right_nodes = {"A": (6.4, 7.9), "B": (8.8, 6.0), "C": (6.4, 6.0), "D": (8.8, 7.9)}
    # Uncrossed edges A-D (if flipped) or A-C and B-D; label nodes A, B, C, D matching tour A->B..C->D becomes A->C..B->D
    ax_geom.plot([6.4, 6.4], [7.9, 6.0], color=COLORS["optimal"], lw=2.4)
    ax_geom.plot([8.8, 8.8], [6.0, 7.9], color=COLORS["optimal"], lw=2.4)
    ax_geom.plot(
        [6.4, 7.6, 8.8],
        [6.0, 5.45, 6.0],
        color=COLORS["two_opt_hc"],
        lw=1.6,
        linestyle="--",
    )
    for lbl, (x, y) in right_nodes.items():
        ax_geom.scatter(
            [x], [y], s=140, color="#FFFFFF", edgecolor=COLORS["ink"], lw=1.3, zorder=5
        )
        ax_geom.text(
            x,
            y,
            lbl,
            ha="center",
            va="center",
            fontsize=8.5,
            fontweight="bold",
            zorder=6,
        )
    ax_geom.text(
        7.6,
        8.45,
        "Uncrossed (A-C, B-D); C..B reversed",
        ha="center",
        fontsize=8.0,
        color=COLORS["optimal"],
    )

    # Bottom half (y in [0.4, 4.6]): 2-City Swap breaks 4 edges and often keeps or adds crossings
    ax_geom.text(
        0.4,
        4.45,
        "2-City Swap: replaces up to 4 edges, easily introduces new crossings",
        fontsize=9.0,
        fontweight="bold",
        color=COLORS["swap_8"],
    )
    chain_before = [(1.0, 2.2), (1.9, 3.1), (2.7, 1.5), (3.5, 3.1), (4.3, 2.2)]
    xs_b, ys_b = zip(*chain_before, strict=True)
    ax_geom.plot(xs_b, ys_b, color=COLORS["muted"], lw=2.0)
    chain_lbls = ["1", "2*", "3", "4*", "5"]
    for lbl, (x, y) in zip(chain_lbls, chain_before, strict=True):
        is_sw = "*" in lbl
        ax_geom.scatter(
            [x],
            [y],
            s=140,
            color="#FEF3C7" if is_sw else "#FFFFFF",
            edgecolor=COLORS["swap_8"] if is_sw else COLORS["ink"],
            lw=1.4,
            zorder=5,
        )
        ax_geom.text(
            x,
            y,
            lbl,
            ha="center",
            va="center",
            fontsize=8.0,
            fontweight="bold",
            zorder=6,
        )
    ax_geom.text(
        2.65,
        0.75,
        "Swap cities 2 and 4",
        ha="center",
        fontsize=8.0,
        color=COLORS["ink"],
    )

    ax_geom.annotate(
        "",
        xy=(5.6, 2.3),
        xytext=(4.7, 2.3),
        arrowprops={"arrowstyle": "->", "lw": 1.8, "color": COLORS["ink"]},
    )
    ax_geom.text(
        5.15,
        2.65,
        "4 edges\nrewired",
        ha="center",
        va="bottom",
        fontsize=7.8,
        color=COLORS["ink"],
    )

    chain_after = [(6.0, 2.2), (8.5, 3.1), (7.7, 1.5), (6.9, 3.1), (9.4, 2.2)]
    xs_a, ys_a = zip(*chain_after, strict=True)
    ax_geom.plot(xs_a, ys_a, color=COLORS["swap_8"], lw=2.2)
    after_lbls = ["1", "4*", "3", "2*", "5"]
    for lbl, (x, y) in zip(after_lbls, chain_after, strict=True):
        is_sw = "*" in lbl
        ax_geom.scatter(
            [x],
            [y],
            s=140,
            color="#FEE2E2" if is_sw else "#FFFFFF",
            edgecolor=COLORS["swap_8"] if is_sw else COLORS["ink"],
            lw=1.4,
            zorder=5,
        )
        ax_geom.text(
            x,
            y,
            lbl,
            ha="center",
            va="center",
            fontsize=8.0,
            fontweight="bold",
            zorder=6,
        )
    ax_geom.text(
        7.7,
        0.75,
        "Crossed topology traps Swap HC (3,832.7 km 1x mean)",
        ha="center",
        fontsize=8.0,
        color=COLORS["swap_8"],
    )

    # Panel B: SA Metropolis acceptance curves on our exact N = 27 matrix T0 and alpha = 0.995.
    t0 = _estimate_initial_temp(matrix)
    alpha = 0.995
    steps = np.arange(0, 4501, 25)
    temps = t0 * (alpha**steps)
    deltas = [
        (25.0, "Delta = +25 km (small uphill)", COLORS["optimal"], "-"),
        (75.0, "Delta = +75 km (medium uphill)", COLORS["ga"], "--"),
        (150.0, "Delta = +150 km (ridge hop)", COLORS["sa"], "-."),
        (300.0, "Delta = +300 km (major detour)", COLORS["swap_8"], ":"),
    ]
    for delta, label, col, ls in deltas:
        probs = np.exp(-delta / np.maximum(temps, 1e-12)) * 100.0
        ax_metro.plot(steps, probs, color=col, linestyle=ls, linewidth=2.1, label=label)

    ax_metro.axvline(1000, color=COLORS["muted"], linestyle="--", linewidth=1.0)
    ax_metro.text(
        1060,
        52.0,
        f"T0 = {t0:.1f} km, alpha = 0.995\nAfter step ~1,000 (T < 1.1 km):\nuphill moves freeze; final 3,500\nsteps settle into greedy 2-opt",
        fontsize=8.0,
        color=COLORS["ink"],
        bbox={
            "boxstyle": "round,pad=0.35",
            "facecolor": "#F8FAFC",
            "edgecolor": "#CBD5E1",
        },
    )
    ax_metro.set_xlim(0, 4500)
    ax_metro.set_ylim(-2, 102)
    ax_metro.set_xlabel("Simulated Annealing Step (Total = 4,500)")
    ax_metro.set_ylabel("Metropolis Uphill Acceptance Probability (%)")
    ax_metro.set_title("B. Simulated Annealing Exploration-to-Exploitation Schedule")
    ax_metro.grid(True, color=COLORS["grid"], linestyle="--", linewidth=0.7)
    ax_metro.spines["top"].set_visible(False)
    ax_metro.spines["right"].set_visible(False)
    ax_metro.legend(loc="upper right", fontsize=8.0)

    fig.suptitle(
        "Why 2-Opt Reversal & Simulated Annealing Outperform Standard Swap Hill Climbing",
        fontsize=12.5,
        fontweight="bold",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def run_all_ablations(
    csv_path: Path = DEFAULT_CSV_PATH,
    json_path: Path = DEFAULT_JSON_PATH,
    figures_dir: Path = DEFAULT_FIGURES_DIR,
    base_seed: int = 311,
    ablation_trials: int = 30,
    scaling_trials: int = 10,
) -> dict[str, Any]:
    """Execute local-search ablations, memetic GA ablation, scaling tests, and stats."""
    cities = load_governorates_from_csv(csv_path)
    by_id = {g.id: g for g in cities}
    start_idx = next((idx for idx, g in enumerate(cities) if g.id == "cairo"), 0)
    matrix = build_distance_matrix(cities)

    seeds = [base_seed + 17 * idx for idx in range(ablation_trials)]

    ls_specs = (
        (
            "swap_hc_1start",
            "Swap HC (1 start)",
            lambda m, s, sd: _solve_swap_hill_climbing(m, s, sd, restarts=1),
        ),
        (
            "swap_hc_8restarts",
            "Swap HC (8 restarts)",
            lambda m, s, sd: _solve_swap_hill_climbing(m, s, sd, restarts=8),
        ),
        (
            "two_opt_hc_1start",
            "2-Opt HC (1 start)",
            lambda m, s, sd: solve_hill_climbing_2opt(m, s, sd, restarts=1),
        ),
        (
            "two_opt_hc_8restarts",
            "2-Opt HC (8 restarts)",
            lambda m, s, sd: solve_hill_climbing_2opt(m, s, sd, restarts=8),
        ),
        (
            "sa_pure",
            "Pure SA (no 2-opt polish)",
            lambda m, s, sd: _solve_sa_pure(m, s, sd),
        ),
        (
            "sa_with_polish",
            "Simulated Annealing (+2-opt polish)",
            lambda m, s, sd: solve_simulated_annealing(m, s, sd),
        ),
        (
            "local_beam_det",
            "Local Beam Search (k=6, det.)",
            lambda m, s, sd: solve_local_beam_search(
                m, s, sd, beam_width=6, stochastic=False
            ),
        ),
        (
            "local_beam_stoch",
            "Stochastic Beam Search (k=6)",
            lambda m, s, sd: solve_local_beam_search(
                m, s, sd, beam_width=6, stochastic=True
            ),
        ),
    )

    local_search_summary: dict[str, Any] = {}
    ls_raw_trials: dict[str, list[float]] = {}
    for key, label, fn in ls_specs:
        res_list = [fn(matrix, start_idx, sd) for sd in seeds]
        local_search_summary[key] = _summarize_trials(res_list, label)
        ls_raw_trials[key] = [r.distance_km for r in res_list]

    ga_pure_res = [_solve_ga_pure(matrix, start_idx, sd) for sd in seeds]
    ga_mem_res = [solve_genetic_algorithm(matrix, start_idx, sd) for sd in seeds]
    ga_ablation = {
        "ga_pure": _summarize_trials(ga_pure_res, "Pure GA (OX1, no 2-opt polish)"),
        "ga_memetic": _summarize_trials(ga_mem_res, "Memetic GA (OX1 + 2-opt polish)"),
    }
    ga_pure_raw = [r.distance_km for r in ga_pure_res]
    ga_mem_raw = [r.distance_km for r in ga_mem_res]

    # Matched blocks across the 6 local search variants (n = 30 blocks, k = 6 treatments).
    ls_keys = [k for k, _, _ in ls_specs]
    blocks = [[ls_raw_trials[k][i] for k in ls_keys] for i in range(ablation_trials)]
    friedman = _friedman_test(blocks)
    friedman["method_order"] = ls_keys

    # Planned two-sided paired Wilcoxon signed-rank contrasts with Holm-Bonferroni correction.
    contrast_defs = [
        (
            "two_opt_hc_8_vs_swap_hc_8",
            "2-Opt HC (8x) vs Swap HC (8x)",
            ls_raw_trials["two_opt_hc_8restarts"],
            ls_raw_trials["swap_hc_8restarts"],
        ),
        (
            "two_opt_hc_8_vs_two_opt_hc_1",
            "2-Opt HC (8x) vs 2-Opt HC (1x)",
            ls_raw_trials["two_opt_hc_8restarts"],
            ls_raw_trials["two_opt_hc_1start"],
        ),
        (
            "two_opt_hc_8_vs_sa_polish",
            "2-Opt HC (8x) vs SA (+2-opt)",
            ls_raw_trials["two_opt_hc_8restarts"],
            ls_raw_trials["sa_with_polish"],
        ),
        (
            "sa_polish_vs_sa_pure",
            "SA (+2-opt) vs Pure SA",
            ls_raw_trials["sa_with_polish"],
            ls_raw_trials["sa_pure"],
        ),
        ("ga_memetic_vs_ga_pure", "Memetic GA vs Pure GA", ga_mem_raw, ga_pure_raw),
        (
            "swap_hc_8_vs_swap_hc_1",
            "Swap HC (8x) vs Swap HC (1x)",
            ls_raw_trials["swap_hc_8restarts"],
            ls_raw_trials["swap_hc_1start"],
        ),
        (
            "local_beam_det_vs_stoch",
            "Local Beam (det.) vs Stochastic Beam",
            ls_raw_trials["local_beam_det"],
            ls_raw_trials["local_beam_stoch"],
        ),
        (
            "local_beam_det_vs_two_opt_hc_8",
            "Local Beam (k=6) vs 2-Opt HC (8x)",
            ls_raw_trials["local_beam_det"],
            ls_raw_trials["two_opt_hc_8restarts"],
        ),
    ]

    raw_contrasts: list[dict[str, Any]] = []
    for cid, cname, vec_a, vec_b in contrast_defs:
        w = _wilcoxon_signed_rank(vec_a, vec_b)
        diffs = [a - b for a, b in zip(vec_a, vec_b, strict=True)]
        ci_lo, ci_hi = _bootstrap_ci(diffs)
        raw_contrasts.append(
            {
                "id": cid,
                "comparison": cname,
                "mean_diff_km": round(statistics.mean(diffs), 4),
                "median_diff_km": round(statistics.median(diffs), 4),
                "diff_ci95_low_km": round(ci_lo, 4),
                "diff_ci95_high_km": round(ci_hi, 4),
                **w,
            }
        )

    # Apply Holm-Bonferroni step-down adjustment across all 6 contrasts.
    sorted_order = sorted(
        range(len(raw_contrasts)), key=lambda idx: raw_contrasts[idx]["p_value"]
    )
    running_max = 0.0
    m_tests = len(raw_contrasts)
    for rank_idx, orig_idx in enumerate(sorted_order):
        adj = min(1.0, raw_contrasts[orig_idx]["p_value"] * (m_tests - rank_idx))
        running_max = max(running_max, adj)
        raw_contrasts[orig_idx]["p_holm"] = running_max

    # Problem scaling across N = 10, 15, 20, 27.
    remaining_ids = [g.id for g in cities if g.id not in SCALING_ORDER_IDS]
    full_order_ids = [*SCALING_ORDER_IDS, *remaining_ids]
    scaling_results: list[dict[str, Any]] = []
    scale_seeds = [base_seed + 17 * idx for idx in range(scaling_trials)]
    scale_solvers = (
        ("genetic_algorithm", "Memetic GA", solve_genetic_algorithm),
        ("simulated_annealing", "Simulated Annealing", solve_simulated_annealing),
        ("hill_climbing", "2-Opt Hill Climbing", solve_hill_climbing_2opt),
        ("local_beam", "Local Beam Search", solve_local_beam_search),
        ("nearest_neighbor", "Nearest Neighbor", solve_nearest_neighbor),
    )

    for n_val in (10, 15, 20, 27):
        subset = (
            list(cities)
            if n_val == 27
            else [by_id[cid] for cid in full_order_ids[:n_val]]
        )
        sub_start = next((idx for idx, g in enumerate(subset) if g.id == "cairo"), 0)
        sub_matrix = build_distance_matrix(subset)
        rand_batch = generate_random_tours(
            sub_matrix, count=10, start_index=sub_start, seed=base_seed
        )
        solvers_n: dict[str, Any] = {}
        for key, label, fn in scale_solvers:
            trials = [
                fn(sub_matrix, start_index=sub_start, seed=sd) for sd in scale_seeds
            ]
            solvers_n[key] = _summarize_trials(trials, label)
        scaling_results.append(
            {
                "city_count": len(subset),
                "random_mean_km": round(rand_batch.mean_distance_km, 4),
                "random_best_km": round(rand_batch.best.distance_km, 4),
                "solvers": solvers_n,
            }
        )

    out_payload: dict[str, Any] = {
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
            "base_seed": base_seed,
            "ablation_trials": ablation_trials,
            "scaling_trials": scaling_trials,
            "city_count": len(cities),
            "start_id": cities[start_idx].id,
            "bootstrap_resamples": 5000,
        },
        "local_search_ablation": local_search_summary,
        "ga_memetic_ablation": ga_ablation,
        "statistics": {
            "friedman_local_search": friedman,
            "wilcoxon_holm_contrasts": raw_contrasts,
        },
        "scaling_study": scaling_results,
    }

    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(out_payload, indent=2), encoding="utf-8")

    _plot_fig8_local_search(
        local_search_summary, figures_dir / "fig8_local_search_ablation.png"
    )
    ga_p_adj = next(
        c["p_holm"] for c in raw_contrasts if c["id"] == "ga_memetic_vs_ga_pure"
    )
    _plot_fig9_ga_and_scaling(
        ga_ablation,
        ga_p_adj,
        scaling_results,
        figures_dir / "fig9_memetic_ga_and_scaling.png",
    )
    _plot_fig10_mechanics(
        cities, matrix, figures_dir / "fig10_swap_vs_two_opt_mechanics.png"
    )
    return out_payload


if __name__ == "__main__":
    res = run_all_ablations()
    print(f"Saved {DEFAULT_JSON_PATH}")
    print("\nLocal Search Ablation (n = 30, N = 27):")
    for v in res["local_search_ablation"].values():
        print(
            f"  {v['label']:34s} mean={v['mean_km']:8.2f} +/- {v['sd_km']:6.2f} km "
            f"(CI95 [{v['ci95_low_km']:.2f}, {v['ci95_high_km']:.2f}], rt={v['mean_runtime_ms']:.2f} ms)"
        )
    print("\nGA Memetic Ablation (n = 30, N = 27):")
    for v in res["ga_memetic_ablation"].values():
        print(
            f"  {v['label']:34s} mean={v['mean_km']:8.2f} +/- {v['sd_km']:6.2f} km "
            f"(rt={v['mean_runtime_ms']:.2f} ms)"
        )
    fr = res["statistics"]["friedman_local_search"]
    print(
        f"\nFriedman chi2(df={fr['df']}) = {fr['chi2']}, p = {fr['p_value']:.3e}, Kendall W = {fr['kendall_w']}"
    )
    for c in res["statistics"]["wilcoxon_holm_contrasts"]:
        print(
            f"  {c['comparison']:34s} diff={c['mean_diff_km']:+9.2f} km "
            f"(p_holm={c['p_holm']:.3e}, r_rb={c['rank_biserial']:+.3f})"
        )
