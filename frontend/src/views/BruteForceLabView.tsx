/**
 * Brute Force & A* Exact Lab view: runs symmetry-pruned (N - 1)! / 2 enumeration
 * alongside A* Search with an admissible Prim's MST heuristic on 3-10 cities, then
 * measures every heuristic solver's optimality gap against the proven global optimum.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Compass, Play, ShieldCheck, Timer } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EgyptMap } from "../components/EgyptMap";
import { GovernorateSelector } from "../components/GovernorateSelector";
import { KpiMetricCard } from "../components/KpiMetricCard";
import { ApiError, compareBruteForce } from "../lib/api";
import {
  formatInt,
  formatKm,
  formatMs,
  getChartTheme,
  parseOptionalSeed,
} from "../lib/format";
import type {
  CompareBruteForceResponse,
  Governorate,
  WorkspaceViewProps,
} from "../types/tour";

const BRUTE_FORCE_MIN = 3;
const BRUTE_FORCE_MAX = 10;

/** Compute exact (N - 1)! / 2 symmetric cycle count for N <= 12 without overflowing UI labels. */
function computeUniqueCyclesLabel(n: number): string {
  if (n < 3) return "0";
  if (n <= 12) {
    let fact = 1;
    for (let i = 2; i < n; i += 1) {
      fact *= i;
    }
    return formatInt(Math.floor(fact / 2));
  }
  return `(${n - 1})!/2 (combinatorial explosion)`;
}

/** Pick up to limit cities starting from homeId so preset buttons always form a valid subset. */
function pickDynamicSubset(governorates: Governorate[], homeId: string, limit: number): string[] {
  const ordered: string[] = [];
  const homeGov = governorates.find((g) => g.id === homeId);
  if (homeGov) {
    ordered.push(homeGov.id);
  }
  for (const gov of governorates) {
    if (ordered.length >= limit) break;
    if (gov.id !== homeGov?.id) {
      ordered.push(gov.id);
    }
  }
  return ordered;
}

export function BruteForceLabView({
  governorates,
  selectedIds,
  homeId,
  geoJson,
  theme,
  onToggleCity,
  onSetHome,
  onSelectMany,
}: WorkspaceViewProps) {
  const [seedInput, setSeedInput] = useState<string>("311");
  const [response, setResponse] = useState<CompareBruteForceResponse | null>(null);
  const [selectedSolver, setSelectedSolver] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const requestIdRef = useRef<number>(0);
  const isMountedRef = useRef<boolean>(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      requestIdRef.current += 1;
    };
  }, []);

  useEffect(() => {
    requestIdRef.current += 1;
    setResponse(null);
    setSelectedSolver(null);
    setError(null);
    setIsLoading(false);
  }, [governorates]);

  const count = selectedIds.length;
  const isValidCount = count >= BRUTE_FORCE_MIN && count <= BRUTE_FORCE_MAX;
  const canRun = isValidCount && !isLoading;

  // Query exact Brute Force + all 4 AI solvers on the bounded 3-10 city subset.
  const runBruteForce = async () => {
    if (!isValidCount) {
      setError(
        `Exact Brute Force requires between ${BRUTE_FORCE_MIN} and ${BRUTE_FORCE_MAX} cities (got ${count}).`,
      );
      return;
    }

    const reqId = ++requestIdRef.current;
    setIsLoading(true);
    setError(null);

    try {
      const result = await compareBruteForce({
        city_ids: selectedIds,
        start_id: homeId || null,
        seed: parseOptionalSeed(seedInput),
      });
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      setResponse(result);
      setSelectedSolver(result.solvers[0]?.algorithm ?? null);
    } catch (err) {
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      const message =
        err instanceof ApiError
          ? err.detail
          : "Unable to run exact Brute Force comparison. Check that the API server is running.";
      setError(message);
    } finally {
      if (isMountedRef.current && requestIdRef.current === reqId) {
        setIsLoading(false);
      }
    }
  };

  const activeHeuristic = useMemo(() => {
    if (!response) return null;
    return (
      response.solvers.find((s) => s.algorithm === selectedSolver) ?? response.solvers[0] ?? null
    );
  }, [response, selectedSolver]);

  const chartTheme = getChartTheme(theme);

  const chartData = useMemo(() => {
    if (!response) return [];
    return [
      {
        name: "Exact Optimal",
        algorithm: "brute_force",
        distance_km: Number(response.optimal_tour.distance_km.toFixed(1)),
      },
      ...response.solvers.map((s) => ({
        name: s.label,
        algorithm: s.algorithm,
        distance_km: Number(s.distance_km.toFixed(1)),
      })),
    ];
  }, [response]);

  return (
    <section
      aria-label="Brute Force Lab"
      className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]"
    >
      <aside className="surface-card flex min-w-0 flex-col gap-4 p-4">
        <div className="flex flex-col gap-1">
          <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
            Exact Optimality Subset (3–10 Cities)
          </h2>
          <p className="m-0 text-xs text-[var(--text-secondary)]">
            Verify heuristic optimality against exhaustive Brute Force and informed A* (MST
            heuristic) exact search.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={governorates.length < 3}
            onClick={() => onSelectMany(pickDynamicSubset(governorates, homeId, 8))}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-semibold text-[var(--accent-teal)] transition-colors hover:bg-[var(--bg-hover)] disabled:opacity-50"
          >
            Pick 8 Cities
          </button>
          <button
            type="button"
            disabled={governorates.length < 3}
            onClick={() => onSelectMany(pickDynamicSubset(governorates, homeId, 10))}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-semibold text-[var(--accent-gold)] transition-colors hover:bg-[var(--bg-hover)] disabled:opacity-50"
          >
            Pick 10 Cities
          </button>
        </div>

        <GovernorateSelector
          governorates={governorates}
          selectedIds={selectedIds}
          homeId={homeId}
          maxSelectableNotice={BRUTE_FORCE_MAX}
          onToggleCity={onToggleCity}
          onSetHome={onSetHome}
          onSelectMany={onSelectMany}
        />

        <div className="flex flex-col gap-3 border-t border-[var(--border-subtle)] pt-3">
          <div className="flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-2 text-xs">
            <span className="text-[var(--text-secondary)]">Unique (N−1)!/2 Cycles</span>
            <span className="font-mono-num font-bold text-[var(--text-primary)]">
              {computeUniqueCyclesLabel(count)}
            </span>
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="bf-seed"
              className="text-xs font-semibold text-[var(--text-secondary)]"
            >
              Heuristic Seed (Optional)
            </label>
            <input
              id="bf-seed"
              name="seed"
              type="number"
              inputMode="numeric"
              value={seedInput}
              placeholder="Random"
              onChange={(e) => setSeedInput(e.target.value)}
              className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
            />
          </div>

          {!isValidCount ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-[var(--radius-sm)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-2.5 py-2 text-xs text-[var(--status-error)]"
            >
              <AlertCircle aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>
                Combinatorial guard (N−1)!/2 enforces 3 to 10 cities (currently {count}). Use Pick 8
                Cities or Pick 10 Cities above.
              </span>
            </div>
          ) : null}

          <button
            type="button"
            disabled={!canRun}
            onClick={() => void runBruteForce()}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-[var(--radius-sm)] bg-[var(--status-optimal)] px-3 py-2 text-xs font-bold text-[#070B14] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play aria-hidden="true" className="h-3.5 w-3.5" />
            <span>{isLoading ? "Solving Exact Tour…" : "Run Exact Brute Force"}</span>
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col gap-4">
        {error ? (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-4 py-2.5 text-xs text-[var(--status-error)]"
          >
            <div className="flex items-center gap-2">
              <AlertCircle aria-hidden="true" className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              disabled={!canRun}
              onClick={() => void runBruteForce()}
              className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--status-error)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--bg-surface)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Retry
            </button>
          </div>
        ) : null}

        {response ? (
          <div className="rounded-[var(--radius-md)] border border-[var(--status-optimal)] bg-[var(--status-optimal-soft)] px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <ShieldCheck
                  aria-hidden="true"
                  className="h-5 w-5 shrink-0 text-[var(--status-optimal)]"
                />
                <div>
                  <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                    Exact Global Optimum Verified ({response.city_count} Cities)
                  </h2>
                  <p className="m-0 text-xs text-[var(--text-secondary)]">
                    Evaluated all{" "}
                    <span className="font-mono-num font-bold text-[var(--text-primary)]">
                      {formatInt(response.unique_cycles_evaluated)}
                    </span>{" "}
                    unique symmetric cycles.
                  </p>
                </div>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="font-mono-num text-xl font-bold text-[var(--status-optimal)]">
                  {formatKm(response.optimal_tour.distance_km)} km
                </span>
                <span className="font-mono-num text-xs text-[var(--text-secondary)]">
                  ({formatMs(response.optimal_tour.runtime_ms, 2)} ms)
                </span>
              </div>
            </div>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiMetricCard
            title="Exact Optimal Length"
            value={response ? formatKm(response.optimal_tour.distance_km) : "—"}
            unit={response ? "km" : undefined}
            subtitle={response ? "Guaranteed global minimum" : "3–10 city exact solver"}
            accent="optimal"
            icon={<ShieldCheck className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Unique Cycles Evaluated"
            value={response ? formatInt(response.unique_cycles_evaluated) : "—"}
            subtitle={
              response ? `N=${response.city_count} symmetric (N-1)!/2` : "Uninformed search space"
            }
            accent="teal"
            icon={<CheckCircle2 className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="A* MST Nodes Expanded"
            value={response?.astar_exact ? formatInt(response.astar_exact.nodes_expanded) : "—"}
            subtitle={
              response?.astar_exact
                ? `${response.astar_exact.pruning_ratio_vs_brute_force.toFixed(1)}× fewer than Brute Force`
                : "Admissible Prim MST pruning"
            }
            accent="optimal"
            icon={<Compass className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Exact Runtime (BF / A*)"
            value={response ? formatMs(response.optimal_tour.runtime_ms, 2) : "—"}
            unit={response ? "ms" : undefined}
            subtitle={
              response?.astar_exact
                ? `A* MST: ${formatMs(response.astar_exact.runtime_ms, 2)} ms · peak ${formatInt(response.astar_exact.peak_frontier)}`
                : "Exhaustive vs. informed latency"
            }
            accent="gold"
            icon={<Timer className="h-4 w-4" />}
          />
        </div>

        {response?.astar_exact ? (
          <div
            aria-label="Exact Solvers Comparison: Brute Force vs A* MST"
            className="surface-card flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
          >
            <div className="flex items-center gap-2.5">
              <Compass aria-hidden="true" className="h-4 w-4 shrink-0 text-[var(--accent-teal)]" />
              <div>
                <p className="m-0 font-bold text-[var(--text-primary)]">
                  Informed Exact Proof: {response.astar_exact.label}
                </p>
                <p className="m-0 text-[11px] text-[var(--text-secondary)]">
                  Matches Brute Force exact optimum ({formatKm(response.astar_exact.distance_km)} km)
                  expanding only{" "}
                  <span className="font-mono-num font-bold text-[var(--text-primary)]">
                    {formatInt(response.astar_exact.nodes_expanded)}
                  </span>{" "}
                  states (peak frontier{" "}
                  <span className="font-mono-num font-semibold text-[var(--text-primary)]">
                    {formatInt(response.astar_exact.peak_frontier)}
                  </span>
                  ) vs.{" "}
                  <span className="font-mono-num font-semibold text-[var(--text-primary)]">
                    {formatInt(response.unique_cycles_evaluated)}
                  </span>{" "}
                  cycles.
                </p>
              </div>
            </div>
            <span className="font-mono-num rounded bg-[var(--status-optimal-soft)] px-2.5 py-1 text-xs font-bold text-[var(--status-optimal)]">
              {response.astar_exact.pruning_ratio_vs_brute_force.toFixed(1)}× Pruning Ratio
            </span>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
          <EgyptMap
            cities={governorates}
            selectedIds={selectedIds}
            homeId={homeId}
            primaryRoute={response?.optimal_tour.tour_ids ?? []}
            secondaryRoute={activeHeuristic?.tour_ids ?? []}
            primaryLabel="Exact Optimal Tour"
            secondaryLabel={activeHeuristic ? `${activeHeuristic.label}` : undefined}
            primaryColor={chartTheme.optimal}
            secondaryColor={chartTheme.gold}
            geoJson={geoJson}
            theme={theme}
            onCityClick={(city) => onToggleCity(city.id)}
            className="min-h-[420px]"
          />

          <div className="surface-card flex min-w-0 flex-col gap-3 p-4">
            <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
              AI Optimality Gap vs. Exact
            </h2>

            {response ? (
              <>
                <ul className="m-0 flex list-none flex-col gap-2 p-0">
                  {response.solvers.map((solver) => {
                    const isSelected = activeHeuristic?.algorithm === solver.algorithm;
                    const matchesOptimal = solver.is_optimal || solver.optimality_gap_pct === 0;
                    return (
                      <li key={solver.algorithm}>
                        <button
                          type="button"
                          onClick={() => setSelectedSolver(solver.algorithm)}
                          aria-pressed={isSelected}
                          className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-[var(--radius-sm)] border px-3 py-2 text-left transition-colors ${
                            isSelected
                              ? "border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]"
                              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)]"
                          }`}
                        >
                          <div className="flex min-w-0 flex-col gap-0.5">
                            <span className="truncate text-xs font-bold text-[var(--text-primary)]">
                              {solver.label}
                            </span>
                            <span className="font-mono-num text-[11px] text-[var(--text-secondary)]">
                              {formatKm(solver.distance_km)} km · {formatMs(solver.runtime_ms, 2)}{" "}
                              ms
                            </span>
                          </div>
                          <span
                            className={`font-mono-num shrink-0 rounded px-2 py-0.5 text-[11px] font-bold ${
                              matchesOptimal
                                ? "bg-[var(--status-optimal-soft)] text-[var(--status-optimal)]"
                                : "bg-[var(--status-error-soft)] text-[var(--status-error)]"
                            }`}
                          >
                            {matchesOptimal
                              ? "0.00% Optimal"
                              : `+${solver.optimality_gap_pct.toFixed(2)}%`}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>

                <div className="h-44 w-full border-t border-[var(--border-subtle)] pt-3">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.grid} />
                      <XAxis dataKey="name" stroke={chartTheme.axis} tick={{ fontSize: 10 }} />
                      <YAxis
                        stroke={chartTheme.axis}
                        tick={{ fontSize: 11 }}
                        domain={["auto", "auto"]}
                      />
                      <Tooltip
                        cursor={chartTheme.barCursor}
                        contentStyle={chartTheme.tooltipContentStyle}
                        itemStyle={chartTheme.tooltipItemStyle}
                        labelStyle={chartTheme.tooltipLabelStyle}
                      />
                      <Bar
                        dataKey="distance_km"
                        name="Distance (km)"
                        fill={chartTheme.gold}
                        radius={[4, 4, 0, 0]}
                      >
                        {chartData.map((entry) => (
                          <Cell
                            key={entry.algorithm}
                            fill={
                              entry.algorithm === "brute_force"
                                ? chartTheme.optimal
                                : chartTheme.gold
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </>
            ) : (
              <p className="m-0 rounded-[var(--radius-sm)] border border-dashed border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-8 text-center text-xs text-[var(--text-muted)]">
                Pick 8 or 10 cities and run Exact Brute Force to measure the optimality gap of each
                AI algorithm.
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
