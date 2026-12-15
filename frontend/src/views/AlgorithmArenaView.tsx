/**
 * Algorithm Arena view: benchmarks GA, Simulated Annealing, 2-Opt Hill Climbing,
 * Local Beam Search, and Nearest Neighbor side by side against a random valid tour baseline.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Award, Play, Shuffle, Timer } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EgyptMap } from "../components/EgyptMap";
import { GovernorateSelector } from "../components/GovernorateSelector";
import { KpiMetricCard } from "../components/KpiMetricCard";
import { ApiError, compareAlgorithms } from "../lib/api";
import {
  formatInt,
  formatKm,
  formatMs,
  getChartTheme,
  parseClampedInt,
  parseOptionalSeed,
} from "../lib/format";
import type { CompareAlgorithmsResponse, WorkspaceViewProps } from "../types/tour";

const SOLVER_NOTES: Record<string, string> = {
  genetic_algorithm: "OX1 crossover + 2-opt elite polish",
  simulated_annealing: "Metropolis 2-opt swaps + geometric cooling",
  hill_climbing: "Multi-start steepest 2-opt local search",
  local_beam: "Parallel k-beam shared 2-opt pool",
  nearest_neighbor: "Deterministic greedy O(N^2) baseline",
};

export function AlgorithmArenaView({
  governorates,
  selectedIds,
  homeId,
  geoJson,
  theme,
  onToggleCity,
  onSetHome,
  onSelectMany,
}: WorkspaceViewProps) {
  const [trialsInput, setTrialsInput] = useState<string>("5");
  const [randomCountInput, setRandomCountInput] = useState<string>("10");
  const [seedInput, setSeedInput] = useState<string>("311");
  const [response, setResponse] = useState<CompareAlgorithmsResponse | null>(null);
  const [selectedAlgorithm, setSelectedAlgorithm] = useState<string | null>(null);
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
    setSelectedAlgorithm(null);
    setError(null);
    setIsLoading(false);
  }, [governorates]);

  const canRun = selectedIds.length >= 3 && !isLoading;

  // Execute seeded multi-trial benchmark for all 5 AI solvers on the current subset.
  const runComparison = async () => {
    if (selectedIds.length < 3) {
      setError("Select at least 3 governorates to benchmark algorithms.");
      return;
    }

    const reqId = ++requestIdRef.current;
    setIsLoading(true);
    setError(null);

    const clampedTrials = parseClampedInt(trialsInput, 1, 15, 5);
    const clampedRandom = parseClampedInt(randomCountInput, 1, 50, 10);
    setTrialsInput(String(clampedTrials));
    setRandomCountInput(String(clampedRandom));

    try {
      const result = await compareAlgorithms({
        city_ids: selectedIds,
        start_id: homeId || null,
        trials: clampedTrials,
        random_count: clampedRandom,
        seed: parseOptionalSeed(seedInput),
      });
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      setResponse(result);
      setSelectedAlgorithm(result.results[0]?.algorithm ?? null);
    } catch (err) {
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      const message =
        err instanceof ApiError
          ? err.detail
          : "Unable to run 5-algorithm comparison. Check that the API server is running.";
      setError(message);
    } finally {
      if (isMountedRef.current && requestIdRef.current === reqId) {
        setIsLoading(false);
      }
    }
  };

  const chartTheme = getChartTheme(theme);

  const getColor = (algo: string) => {
    if (algo === "genetic_algorithm") return chartTheme.gold;
    if (algo === "simulated_annealing") return chartTheme.sa;
    if (algo === "hill_climbing") return chartTheme.hc;
    if (algo === "local_beam") return chartTheme.beam;
    if (algo === "nearest_neighbor") return chartTheme.teal;
    return chartTheme.gold;
  };

  const activeSolver = useMemo(() => {
    if (!response) return null;
    return (
      response.results.find((r) => r.algorithm === selectedAlgorithm) ?? response.results[0] ?? null
    );
  }, [response, selectedAlgorithm]);

  const bestSolver = response?.results[0] ?? null;

  const barData = useMemo(() => {
    if (!response) return [];
    return [
      ...response.results.map((r) => ({
        name: r.label,
        algorithm: r.algorithm,
        best_km: Number(r.distance_km.toFixed(1)),
        mean_km: Number(r.mean_distance_km.toFixed(1)),
        runtime_ms: Number(r.runtime_ms.toFixed(1)),
      })),
      {
        name: "Random Baseline",
        algorithm: "random",
        best_km: Number(response.random_baseline.best_km.toFixed(1)),
        mean_km: Number(response.random_baseline.mean_km.toFixed(1)),
        runtime_ms: 0,
      },
    ];
  }, [response]);

  // Align all solver convergence traces along shared rounded 0-100% progress buckets
  // so Recharts can render them on a single X axis.
  const convergenceSeries = useMemo(() => {
    if (!response) return [];
    const progressBuckets = new Set<number>();
    for (const item of response.results) {
      for (const pt of item.convergence) {
        progressBuckets.add(Math.round(pt.progress_pct));
      }
    }
    const sortedPct = Array.from(progressBuckets).sort((a, b) => a - b);

    return sortedPct.map((pct) => {
      const row: Record<string, number> = { progress_pct: pct };
      for (const item of response.results) {
        const match = item.convergence.find((pt) => Math.round(pt.progress_pct) === pct);
        if (match) {
          row[item.algorithm] = Number(match.distance_km.toFixed(1));
        }
      }
      return row;
    });
  }, [response]);

  return (
    <section
      aria-label="Algorithm Arena"
      className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]"
    >
      <aside className="surface-card flex min-w-0 flex-col gap-4 p-4">
        <div className="flex flex-col gap-1">
          <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
            5-Algorithm Benchmark Config
          </h2>
          <p className="m-0 text-xs text-[var(--text-secondary)]">
            Compare GA, Simulated Annealing, 2-Opt Hill Climbing, Local Beam Search, and Nearest
            Neighbor on the exact same subset.
          </p>
        </div>

        <GovernorateSelector
          governorates={governorates}
          selectedIds={selectedIds}
          homeId={homeId}
          onToggleCity={onToggleCity}
          onSetHome={onSetHome}
          onSelectMany={onSelectMany}
        />

        <div className="flex flex-col gap-3 border-t border-[var(--border-subtle)] pt-3">
          <div className="grid grid-cols-2 gap-2">
            <div className="flex flex-col gap-1">
              <label
                htmlFor="arena-trials"
                className="text-xs font-semibold text-[var(--text-secondary)]"
              >
                Trials (1–15)
              </label>
              <input
                id="arena-trials"
                name="trials"
                type="number"
                inputMode="numeric"
                min={1}
                max={15}
                value={trialsInput}
                onChange={(e) => setTrialsInput(e.target.value)}
                onBlur={() => setTrialsInput(String(parseClampedInt(trialsInput, 1, 15, 5)))}
                className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label
                htmlFor="arena-random-count"
                className="text-xs font-semibold text-[var(--text-secondary)]"
              >
                Random Sample
              </label>
              <input
                id="arena-random-count"
                name="random_count"
                type="number"
                inputMode="numeric"
                min={1}
                max={50}
                value={randomCountInput}
                onChange={(e) => setRandomCountInput(e.target.value)}
                onBlur={() =>
                  setRandomCountInput(String(parseClampedInt(randomCountInput, 1, 50, 10)))
                }
                className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
              />
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="arena-seed"
              className="text-xs font-semibold text-[var(--text-secondary)]"
            >
              Seed (Optional)
            </label>
            <input
              id="arena-seed"
              name="seed"
              type="number"
              inputMode="numeric"
              value={seedInput}
              placeholder="Random"
              onChange={(e) => setSeedInput(e.target.value)}
              className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
            />
          </div>

          {selectedIds.length < 3 ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-[var(--radius-sm)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-2.5 py-2 text-xs text-[var(--status-error)]"
            >
              <AlertCircle aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Select at least 3 governorates to run the arena.</span>
            </div>
          ) : null}

          <button
            type="button"
            disabled={!canRun}
            onClick={() => void runComparison()}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-[var(--radius-sm)] bg-[var(--accent-gold)] px-3 py-2 text-xs font-bold text-[#070B14] transition-colors hover:bg-[var(--accent-gold-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play aria-hidden="true" className="h-3.5 w-3.5" />
            <span>{isLoading ? "Running Arena…" : "Run 5-Algorithm Arena"}</span>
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
              disabled={isLoading}
              onClick={() => void runComparison()}
              className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--status-error)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--bg-surface)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Retry
            </button>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <KpiMetricCard
            title="Top Arena Winner"
            value={bestSolver ? formatKm(bestSolver.distance_km) : "—"}
            unit={bestSolver ? "km" : undefined}
            subtitle={bestSolver ? bestSolver.label : "Run arena to compare"}
            accent="gold"
            icon={<Award className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Random Baseline Mean"
            value={response ? formatKm(response.random_baseline.mean_km) : "—"}
            unit={response ? "km" : undefined}
            subtitle={
              response
                ? `Best ${formatKm(response.random_baseline.best_km)} · Worst ${formatKm(response.random_baseline.worst_km)} km`
                : `${parseClampedInt(randomCountInput, 1, 50, 10)} sampled random tours`
            }
            accent="error"
            icon={<Shuffle className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Active Map Inspection"
            value={activeSolver ? formatMs(activeSolver.runtime_ms) : "—"}
            unit={activeSolver ? "ms" : undefined}
            subtitle={
              activeSolver
                ? `${activeSolver.label} (${activeSolver.improvement_vs_random_pct.toFixed(1)}% gain)`
                : "Click a solver row to inspect"
            }
            accent="teal"
            icon={<Timer className="h-4 w-4" />}
          />
        </div>

        <div className="surface-card flex min-w-0 flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
              Solver Quality &amp; Efficiency Leaderboard
            </h2>
            {response ? (
              <span className="font-mono-num text-xs text-[var(--text-muted)]">
                {response.trials} trials · {response.selected_cities.length} cities
              </span>
            ) : null}
          </div>

          {isLoading ? (
            <div aria-label="Loading arena results" role="status" className="flex flex-col gap-2">
              {[0, 1, 2, 3, 4].map((idx) => (
                <div
                  key={idx}
                  className="h-11 animate-pulse rounded-[var(--radius-sm)] bg-[var(--bg-elevated)]"
                />
              ))}
            </div>
          ) : response ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[11px] font-semibold text-[var(--text-muted)]">
                    <th scope="col" className="py-2 pr-3">
                      Rank
                    </th>
                    <th scope="col" className="py-2 pr-3">
                      Algorithm
                    </th>
                    <th scope="col" className="py-2 pr-3 text-right">
                      Best (km)
                    </th>
                    <th scope="col" className="py-2 pr-3 text-right">
                      Mean (km)
                    </th>
                    <th scope="col" className="py-2 pr-3 text-right">
                      Worst (km)
                    </th>
                    <th scope="col" className="py-2 pr-3 text-right">
                      Runtime (ms)
                    </th>
                    <th scope="col" className="py-2 pr-3 text-right">
                      Evals
                    </th>
                    <th scope="col" className="py-2 text-right">
                      vs Random
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {response.results.map((row) => {
                    const isSelected = activeSolver?.algorithm === row.algorithm;
                    const color = getColor(row.algorithm);
                    return (
                      <tr
                        key={row.algorithm}
                        className={`border-b border-[var(--border-subtle)] transition-colors ${
                          isSelected ? "bg-[var(--bg-elevated)]" : "hover:bg-[var(--bg-hover)]"
                        }`}
                      >
                        <td className="font-mono-num py-2 pr-3 font-bold text-[var(--text-primary)]">
                          #{row.rank}
                        </td>
                        <td className="py-2 pr-3">
                          <button
                            type="button"
                            onClick={() => setSelectedAlgorithm(row.algorithm)}
                            aria-pressed={isSelected}
                            className="flex cursor-pointer items-center gap-2 bg-transparent p-0 text-left font-semibold text-[var(--text-primary)]"
                          >
                            <span
                              aria-hidden="true"
                              className="h-2.5 w-2.5 shrink-0 rounded-full"
                              style={{ backgroundColor: color }}
                            />
                            <span>{row.label}</span>
                          </button>
                          <p className="m-0 pl-4.5 text-[11px] text-[var(--text-muted)]">
                            {SOLVER_NOTES[row.algorithm] ?? ""}
                          </p>
                        </td>
                        <td className="font-mono-num py-2 pr-3 text-right font-bold text-[var(--text-primary)]">
                          {formatKm(row.distance_km)}
                        </td>
                        <td className="font-mono-num py-2 pr-3 text-right text-[var(--text-secondary)]">
                          {formatKm(row.mean_distance_km)}
                        </td>
                        <td className="font-mono-num py-2 pr-3 text-right text-[var(--text-secondary)]">
                          {formatKm(row.worst_distance_km)}
                        </td>
                        <td className="font-mono-num py-2 pr-3 text-right text-[var(--text-secondary)]">
                          {formatMs(row.runtime_ms)}
                        </td>
                        <td className="font-mono-num py-2 pr-3 text-right text-[var(--text-muted)]">
                          {formatInt(row.evaluations)}
                        </td>
                        <td className="font-mono-num py-2 text-right font-semibold text-[var(--status-optimal)]">
                          +{row.improvement_vs_random_pct.toFixed(1)}%
                        </td>
                      </tr>
                    );
                  })}
                  <tr className="bg-[var(--bg-surface)] text-[var(--text-secondary)]">
                    <td className="font-mono-num py-2 pr-3">—</td>
                    <td className="py-2 pr-3 font-medium">
                      Random Baseline ({response.random_baseline.count} samples)
                    </td>
                    <td className="font-mono-num py-2 pr-3 text-right">
                      {formatKm(response.random_baseline.best_km)}
                    </td>
                    <td className="font-mono-num py-2 pr-3 text-right">
                      {formatKm(response.random_baseline.mean_km)}
                    </td>
                    <td className="font-mono-num py-2 pr-3 text-right">
                      {formatKm(response.random_baseline.worst_km)}
                    </td>
                    <td className="font-mono-num py-2 pr-3 text-right">—</td>
                    <td className="font-mono-num py-2 pr-3 text-right">—</td>
                    <td className="font-mono-num py-2 text-right">0.0%</td>
                  </tr>
                </tbody>
              </table>
            </div>
          ) : (
            <p className="m-0 rounded-[var(--radius-sm)] border border-dashed border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-6 text-center text-xs text-[var(--text-muted)]">
              Run the 5-Algorithm Arena to compare solution quality, stability, and convergence
              speed.
            </p>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-3">
            <EgyptMap
              cities={governorates}
              selectedIds={selectedIds}
              homeId={homeId}
              primaryRoute={activeSolver?.tour_ids ?? []}
              primaryLabel={activeSolver ? `${activeSolver.label} Route` : "Arena Route"}
              primaryColor={activeSolver ? getColor(activeSolver.algorithm) : "var(--accent-gold)"}
              secondaryRoute={
                activeSolver && bestSolver && activeSolver.algorithm !== bestSolver.algorithm
                  ? bestSolver.tour_ids
                  : []
              }
              secondaryLabel={
                activeSolver && bestSolver && activeSolver.algorithm !== bestSolver.algorithm
                  ? `#1 ${bestSolver.label}`
                  : undefined
              }
              geoJson={geoJson}
              theme={theme}
              onCityClick={(city) => onToggleCity(city.id)}
              className="min-h-[380px]"
            />
          </div>

          <div className="flex min-w-0 flex-col gap-4">
            <div className="surface-card flex min-w-0 flex-col gap-2 p-4">
              <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                Normalized Convergence Overlay (0%–100%)
              </h2>
              <div className="h-44 w-full">
                {response ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={convergenceSeries}
                      margin={{ top: 8, right: 12, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.grid} />
                      <XAxis
                        dataKey="progress_pct"
                        stroke={chartTheme.axis}
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v) => `${v}%`}
                      />
                      <YAxis
                        stroke={chartTheme.axis}
                        tick={{ fontSize: 11 }}
                        domain={["auto", "auto"]}
                      />
                      <Tooltip
                        contentStyle={chartTheme.tooltipContentStyle}
                        itemStyle={chartTheme.tooltipItemStyle}
                        labelStyle={chartTheme.tooltipLabelStyle}
                      />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      {response.results.map((solver) => (
                        <Line
                          key={solver.algorithm}
                          type="monotone"
                          dataKey={solver.algorithm}
                          name={solver.label}
                          stroke={getColor(solver.algorithm)}
                          strokeWidth={2}
                          dot={false}
                          connectNulls
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center rounded-[var(--radius-sm)] border border-dashed border-[var(--border-subtle)] text-xs text-[var(--text-muted)]">
                    Convergence curves appear after benchmarking.
                  </div>
                )}
              </div>
            </div>

            <div className="surface-card flex min-w-0 flex-col gap-2 p-4">
              <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                Best Tour Distance vs. Random Baseline (km)
              </h2>
              <div className="h-44 w-full">
                {response ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={barData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.grid} />
                      <XAxis dataKey="name" stroke={chartTheme.axis} tick={{ fontSize: 10 }} />
                      <YAxis stroke={chartTheme.axis} tick={{ fontSize: 11 }} />
                      <Tooltip
                        cursor={chartTheme.barCursor}
                        contentStyle={chartTheme.tooltipContentStyle}
                        itemStyle={chartTheme.tooltipItemStyle}
                        labelStyle={chartTheme.tooltipLabelStyle}
                      />
                      <Bar
                        dataKey="best_km"
                        name="Best Distance (km)"
                        fill={chartTheme.gold}
                        radius={[4, 4, 0, 0]}
                      >
                        {barData.map((entry) => (
                          <Cell
                            key={entry.algorithm}
                            fill={
                              entry.algorithm === "random"
                                ? chartTheme.error
                                : getColor(entry.algorithm)
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center rounded-[var(--radius-sm)] border border-dashed border-[var(--border-subtle)] text-xs text-[var(--text-muted)]">
                    Distance comparison chart appears after benchmarking.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
