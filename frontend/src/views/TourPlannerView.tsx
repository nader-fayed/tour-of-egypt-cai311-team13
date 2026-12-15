/**
 * Tour Planner view: single-solver batch execution, KPI metrics, map preview,
 * clickable ranked tour list, stop sequence export, and batch/convergence charts.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  FileSpreadsheet,
  Pause,
  Play,
  Route,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
  Sparkles,
  Timer,
  TrendingDown,
} from "lucide-react";
import {
  Area,
  AreaChart,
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
import { TourRankList } from "../components/TourRankList";
import { ApiError, generateTours } from "../lib/api";
import {
  formatKm,
  formatMs,
  getChartTheme,
  parseClampedInt,
  parseOptionalSeed,
} from "../lib/format";
import type {
  Governorate,
  SolverName,
  SolverParams,
  TourGenerateResponse,
  WorkspaceViewProps,
} from "../types/tour";

const ALGORITHM_OPTIONS: { value: SolverName; label: string }[] = [
  { value: "genetic_algorithm", label: "Genetic Algorithm (Best-Fit)" },
  { value: "simulated_annealing", label: "Simulated Annealing" },
  { value: "hill_climbing", label: "2-Opt Hill Climbing" },
  { value: "local_beam", label: "Local Beam Search (k-Beam)" },
  { value: "nearest_neighbor", label: "Nearest Neighbor (Greedy)" },
  { value: "random", label: "Random Valid Sampler" },
];

const PLAYBACK_SPEEDS = [0.5, 1, 2] as const;

function hasTunableParams(algo: SolverName): boolean {
  return (
    algo === "genetic_algorithm" ||
    algo === "simulated_annealing" ||
    algo === "hill_climbing" ||
    algo === "local_beam"
  );
}

export function TourPlannerView({
  governorates,
  selectedIds,
  homeId,
  geoJson,
  theme,
  onToggleCity,
  onSetHome,
  onSelectMany,
}: WorkspaceViewProps) {
  const [countInput, setCountInput] = useState<string>("10");
  const [algorithm, setAlgorithm] = useState<SolverName>("hill_climbing");
  const [seedInput, setSeedInput] = useState<string>("311");
  const [showParams, setShowParams] = useState<boolean>(false);
  const [beamWidthInput, setBeamWidthInput] = useState<string>("6");
  const [stochasticBeam, setStochasticBeam] = useState<boolean>(false);
  const [restartsInput, setRestartsInput] = useState<string>("12");
  const [coolingRateInput, setCoolingRateInput] = useState<string>("0.9965");
  const [saStepsInput, setSaStepsInput] = useState<string>("4500");
  const [gaPopInput, setGaPopInput] = useState<string>("64");
  const [gaGenInput, setGaGenInput] = useState<string>("160");
  const [gaUse2Opt, setGaUse2Opt] = useState<boolean>(true);
  const [response, setResponse] = useState<TourGenerateResponse | null>(null);
  const [selectedRank, setSelectedRank] = useState<number | null>(null);
  const [showHeuristicOverlay, setShowHeuristicOverlay] = useState<boolean>(true);
  const [showBestGhost, setShowBestGhost] = useState<boolean>(true);
  const [itineraryTab, setItineraryTab] = useState<"stops" | "legs">("stops");
  const [playbackIdx, setPlaybackIdx] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [speedIdx, setSpeedIdx] = useState<number>(1);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean>(false);

  const requestIdRef = useRef<number>(0);
  const isMountedRef = useRef<boolean>(true);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      requestIdRef.current += 1;
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const cityLookup = useMemo(() => {
    const record: Record<string, Governorate> = {};
    for (const gov of governorates) {
      record[gov.id] = gov;
    }
    return record;
  }, [governorates]);

  // Clear stale solver results whenever a new CSV dataset replaces governorates.
  useEffect(() => {
    requestIdRef.current += 1;
    setResponse(null);
    setSelectedRank(null);
    setIsPlaying(false);
    setPlaybackIdx(0);
    setError(null);
    setIsLoading(false);
  }, [governorates]);

  const activeTour = useMemo(() => {
    if (!response) return null;
    if (selectedRank !== null) {
      const match = response.tours.find((t) => t.rank === selectedRank);
      if (match) return match;
    }
    return response.best_tour;
  }, [response, selectedRank]);

  const playbackFrames = useMemo(() => response?.playback_frames ?? [], [response]);
  const isViewingBestRank = Boolean(
    response && activeTour && activeTour.rank === response.best_tour.rank,
  );
  const canPlayback = isViewingBestRank && playbackFrames.length > 1;
  const clampedPlaybackIdx = Math.min(playbackIdx, Math.max(0, playbackFrames.length - 1));
  const currentPlaybackFrame = canPlayback ? playbackFrames[clampedPlaybackIdx] : null;
  const playbackSpeed = PLAYBACK_SPEEDS[speedIdx];

  // Advance step-by-step map replay while playing, stopping cleanly on the final frame.
  useEffect(() => {
    if (!isPlaying || !canPlayback) return;
    if (clampedPlaybackIdx >= playbackFrames.length - 1) {
      setIsPlaying(false);
      return;
    }
    const intervalMs = Math.round(520 / playbackSpeed);
    const timer = setTimeout(() => {
      setPlaybackIdx((prev) => Math.min(prev + 1, playbackFrames.length - 1));
    }, intervalMs);
    return () => clearTimeout(timer);
  }, [isPlaying, canPlayback, clampedPlaybackIdx, playbackFrames.length, playbackSpeed]);

  const canGenerate = selectedIds.length >= 3 && !isLoading;

  const buildCustomParams = (): SolverParams | undefined => {
    if (!showParams || !hasTunableParams(algorithm)) return undefined;
    if (algorithm === "local_beam") {
      const bw = parseClampedInt(beamWidthInput, 2, 20, 6);
      setBeamWidthInput(String(bw));
      return { beam_width: bw, stochastic_beam: stochasticBeam };
    }
    if (algorithm === "hill_climbing") {
      const r = parseClampedInt(restartsInput, 1, 32, 12);
      setRestartsInput(String(r));
      return { restarts: r };
    }
    if (algorithm === "simulated_annealing") {
      const steps = parseClampedInt(saStepsInput, 200, 20000, 4500);
      setSaStepsInput(String(steps));
      const parsedCooling = Number.parseFloat(coolingRateInput);
      const cooling = Number.isFinite(parsedCooling)
        ? Math.min(0.9995, Math.max(0.85, parsedCooling))
        : 0.9965;
      setCoolingRateInput(String(cooling));
      return { cooling_rate: cooling, sa_steps: steps };
    }
    if (algorithm === "genetic_algorithm") {
      const pop = parseClampedInt(gaPopInput, 10, 160, 64);
      const gens = parseClampedInt(gaGenInput, 10, 400, 160);
      setGaPopInput(String(pop));
      setGaGenInput(String(gens));
      return { population_size: pop, generations: gens, use_2opt_polish: gaUse2Opt };
    }
    return undefined;
  };

  // Request K seeded runs for the chosen algorithm; requestIdRef drops out-of-order replies.
  const runGeneration = async () => {
    if (selectedIds.length < 3) {
      setError("Select at least 3 governorates to compute a closed-loop tour.");
      return;
    }

    const reqId = ++requestIdRef.current;
    setIsLoading(true);
    setIsPlaying(false);
    setError(null);
    setCopied(false);

    const clampedCount = parseClampedInt(countInput, 1, 20, 10);
    setCountInput(String(clampedCount));
    const customParams = buildCustomParams();

    try {
      const payload = {
        city_ids: selectedIds,
        start_id: homeId || null,
        count: clampedCount,
        algorithm,
        seed: parseOptionalSeed(seedInput),
        ...(customParams ? { params: customParams } : {}),
      };
      const result = await generateTours(payload);
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      setResponse(result);
      setSelectedRank(result.best_tour.rank);
      setPlaybackIdx(Math.max(0, (result.playback_frames?.length ?? 1) - 1));
    } catch (err) {
      if (!isMountedRef.current || requestIdRef.current !== reqId) return;
      const message =
        err instanceof ApiError
          ? err.detail
          : "Unable to generate tours. Check that the API server is running.";
      setError(message);
    } finally {
      if (isMountedRef.current && requestIdRef.current === reqId) {
        setIsLoading(false);
      }
    }
  };

  const itineraryNames = useMemo(() => {
    if (!activeTour) return [];
    return activeTour.tour_ids.map(
      (id) => cityLookup[id]?.capital ?? cityLookup[id]?.governorate ?? id,
    );
  }, [activeTour, cityLookup]);

  const handleCopyItinerary = async () => {
    if (!activeTour) return;
    const text = `${activeTour.label} (Tour #${activeTour.rank}, ${activeTour.distance_km.toFixed(1)} km): ${itineraryNames.join(" -> ")}`;
    try {
      await navigator.clipboard?.writeText(text);
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
      setCopied(true);
      copyTimerRef.current = setTimeout(() => {
        if (isMountedRef.current) {
          setCopied(false);
        }
      }, 2000);
    } catch {
      setCopied(false);
    }
  };

  const handleExportJson = () => {
    if (!activeTour) return;
    const payload = {
      rank: activeTour.rank,
      algorithm: activeTour.algorithm,
      distance_km: activeTour.distance_km,
      runtime_ms: activeTour.runtime_ms,
      stops: activeTour.tour_ids.map((id, index) => ({
        step: index + 1,
        id,
        governorate: cityLookup[id]?.governorate ?? id,
        capital: cityLookup[id]?.capital ?? id,
      })),
      legs: isViewingBestRank ? (response?.best_tour_legs ?? []) : [],
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    if (typeof URL.createObjectURL !== "function") return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `tour-of-egypt-${activeTour.algorithm}-rank-${activeTour.rank}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const handleExportCsv = () => {
    if (!activeTour) return;
    const legs = isViewingBestRank ? (response?.best_tour_legs ?? []) : [];
    const header = "leg,from_id,from_capital,to_id,to_capital,distance_km";
    const rows =
      legs.length > 0
        ? legs.map(
            (leg) =>
              `${leg.index},"${leg.from_id}","${leg.from_capital}","${leg.to_id}","${leg.to_capital}",${leg.distance_km.toFixed(2)}`,
          )
        : activeTour.tour_ids.slice(0, -1).map((fromId, idx) => {
            const toId = activeTour.tour_ids[idx + 1];
            const fromCap = cityLookup[fromId]?.capital ?? fromId;
            const toCap = cityLookup[toId]?.capital ?? toId;
            return `${idx + 1},"${fromId}","${fromCap}","${toId}","${toCap}",`;
          });
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv;charset=utf-8" });
    if (typeof URL.createObjectURL !== "function") return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `tour-of-egypt-${activeTour.algorithm}-rank-${activeTour.rank}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const bestLegs = useMemo(() => response?.best_tour_legs ?? [], [response]);
  const longestLegIdx = useMemo(() => {
    if (bestLegs.length === 0) return -1;
    let maxIdx = bestLegs[0].index;
    let maxVal = bestLegs[0].distance_km;
    for (const leg of bestLegs) {
      if (leg.distance_km > maxVal) {
        maxVal = leg.distance_km;
        maxIdx = leg.index;
      }
    }
    return maxIdx;
  }, [bestLegs]);

  // In random mode, optionally overlay GA's benchmark route; otherwise allow overlaying #1 Best
  // against any lower-ranked tour in the batch.
  const showSecondaryHeuristic = Boolean(
    response?.algorithm === "random" && showHeuristicOverlay && response.best_heuristic_tour,
  );
  const canCompareToBest = Boolean(
    response &&
      response.algorithm !== "random" &&
      activeTour &&
      activeTour.rank !== response.best_tour.rank,
  );
  const secondaryRoute = showSecondaryHeuristic
    ? (response?.best_heuristic_tour.tour_ids ?? [])
    : canCompareToBest && showBestGhost
      ? (response?.best_tour.tour_ids ?? [])
      : [];
  const secondaryLabel = showSecondaryHeuristic
    ? `Best Heuristic (${response?.best_heuristic_tour.label})`
    : canCompareToBest && showBestGhost
      ? `#1 Best (${formatKm(response?.best_tour.distance_km ?? 0)} km)`
      : undefined;

  const displayedPrimaryRoute = currentPlaybackFrame
    ? currentPlaybackFrame.tour_ids
    : (activeTour?.tour_ids ?? []);
  const displayedPrimaryLabel = currentPlaybackFrame
    ? `Step ${currentPlaybackFrame.step} (${formatKm(currentPlaybackFrame.distance_km)} km)`
    : activeTour
      ? `Tour #${activeTour.rank} (${activeTour.label})`
      : "Active Tour";

  const handleTogglePlayback = () => {
    if (!canPlayback) return;
    if (isPlaying) {
      setIsPlaying(false);
      return;
    }
    if (clampedPlaybackIdx >= playbackFrames.length - 1) {
      setPlaybackIdx(0);
    }
    setIsPlaying(true);
  };

  const chartTheme = getChartTheme(theme);

  // Build Recharts bars rounded to 0.1 km so tooltips match KPI formatting.
  const batchChartData = useMemo(() => {
    if (!response) return [];
    return response.tours.map((t) => ({
      name: `#${t.rank}`,
      rank: t.rank,
      distance_km: Number(t.distance_km.toFixed(1)),
    }));
  }, [response]);

  return (
    <section
      aria-label="Tour Planner"
      className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]"
    >
      <aside className="surface-card flex min-w-0 flex-col gap-4 p-4">
        <div className="flex flex-col gap-1">
          <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
            Route Scope &amp; Parameters
          </h2>
          <p className="m-0 text-xs text-[var(--text-secondary)]">
            Pick active governorates, set your Start Hub, and generate closed-loop tours.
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
          <div className="flex flex-col gap-1">
            <label
              htmlFor="planner-algorithm"
              className="text-xs font-semibold text-[var(--text-secondary)]"
            >
              Solver Algorithm
            </label>
            <select
              id="planner-algorithm"
              name="algorithm"
              value={algorithm}
              onChange={(e) => setAlgorithm(e.target.value as SolverName)}
              className="w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
            >
              {ALGORITHM_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="flex flex-col gap-1">
              <label
                htmlFor="planner-count"
                className="text-xs font-semibold text-[var(--text-secondary)]"
              >
                Batch Count (1–20)
              </label>
              <input
                id="planner-count"
                name="count"
                type="number"
                inputMode="numeric"
                min={1}
                max={20}
                value={countInput}
                onChange={(e) => setCountInput(e.target.value)}
                onBlur={() => setCountInput(String(parseClampedInt(countInput, 1, 20, 10)))}
                className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
              />
            </div>

            <div className="flex flex-col gap-1">
              <label
                htmlFor="planner-seed"
                className="text-xs font-semibold text-[var(--text-secondary)]"
              >
                Seed (Optional)
              </label>
              <input
                id="planner-seed"
                name="seed"
                type="number"
                inputMode="numeric"
                value={seedInput}
                placeholder="Random"
                onChange={(e) => setSeedInput(e.target.value)}
                className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
              />
            </div>
          </div>

          {hasTunableParams(algorithm) ? (
            <div className="rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]">
              <button
                type="button"
                aria-expanded={showParams}
                onClick={() => setShowParams((prev) => !prev)}
                className="flex w-full cursor-pointer items-center justify-between gap-2 bg-transparent px-2.5 py-1.5 text-xs font-semibold text-[var(--text-secondary)] transition-colors hover:text-[var(--text-primary)]"
              >
                <span className="inline-flex items-center gap-1.5">
                  <SlidersHorizontal aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent-teal)]" />
                  Tune Hyperparameters
                </span>
                {showParams ? (
                  <ChevronUp aria-hidden="true" className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown aria-hidden="true" className="h-3.5 w-3.5" />
                )}
              </button>

              {showParams ? (
                <div className="flex flex-col gap-2 border-t border-[var(--border-subtle)] px-2.5 py-2">
                  {algorithm === "local_beam" ? (
                    <>
                      <div className="flex flex-col gap-1">
                        <label
                          htmlFor="param-beam-width"
                          className="text-[11px] font-medium text-[var(--text-secondary)]"
                        >
                          Beam Width k (2–20)
                        </label>
                        <input
                          id="param-beam-width"
                          type="number"
                          min={2}
                          max={20}
                          value={beamWidthInput}
                          onChange={(e) => setBeamWidthInput(e.target.value)}
                          className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                        />
                      </div>
                      <label className="flex cursor-pointer items-center gap-2 text-[11px] text-[var(--text-primary)]">
                        <input
                          type="checkbox"
                          checked={stochasticBeam}
                          onChange={(e) => setStochasticBeam(e.target.checked)}
                          className="h-3.5 w-3.5 accent-[var(--accent-teal)]"
                        />
                        Stochastic Beam (softmax sampling)
                      </label>
                    </>
                  ) : null}

                  {algorithm === "hill_climbing" ? (
                    <div className="flex flex-col gap-1">
                      <label
                        htmlFor="param-hc-restarts"
                        className="text-[11px] font-medium text-[var(--text-secondary)]"
                      >
                        Random Restarts (1–32)
                      </label>
                      <input
                        id="param-hc-restarts"
                        type="number"
                        min={1}
                        max={32}
                        value={restartsInput}
                        onChange={(e) => setRestartsInput(e.target.value)}
                        className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                      />
                    </div>
                  ) : null}

                  {algorithm === "simulated_annealing" ? (
                    <div className="grid grid-cols-2 gap-2">
                      <div className="flex flex-col gap-1">
                        <label
                          htmlFor="param-sa-cooling"
                          className="text-[11px] font-medium text-[var(--text-secondary)]"
                        >
                          Cooling α
                        </label>
                        <input
                          id="param-sa-cooling"
                          type="number"
                          step="0.0005"
                          min={0.85}
                          max={0.9995}
                          value={coolingRateInput}
                          onChange={(e) => setCoolingRateInput(e.target.value)}
                          className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label
                          htmlFor="param-sa-steps"
                          className="text-[11px] font-medium text-[var(--text-secondary)]"
                        >
                          Steps
                        </label>
                        <input
                          id="param-sa-steps"
                          type="number"
                          min={200}
                          max={20000}
                          value={saStepsInput}
                          onChange={(e) => setSaStepsInput(e.target.value)}
                          className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                        />
                      </div>
                    </div>
                  ) : null}

                  {algorithm === "genetic_algorithm" ? (
                    <>
                      <div className="grid grid-cols-2 gap-2">
                        <div className="flex flex-col gap-1">
                          <label
                            htmlFor="param-ga-pop"
                            className="text-[11px] font-medium text-[var(--text-secondary)]"
                          >
                            Population
                          </label>
                          <input
                            id="param-ga-pop"
                            type="number"
                            min={10}
                            max={160}
                            value={gaPopInput}
                            onChange={(e) => setGaPopInput(e.target.value)}
                            className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                          />
                        </div>
                        <div className="flex flex-col gap-1">
                          <label
                            htmlFor="param-ga-gen"
                            className="text-[11px] font-medium text-[var(--text-secondary)]"
                          >
                            Generations
                          </label>
                          <input
                            id="param-ga-gen"
                            type="number"
                            min={10}
                            max={400}
                            value={gaGenInput}
                            onChange={(e) => setGaGenInput(e.target.value)}
                            className="font-mono-num w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                          />
                        </div>
                      </div>
                      <label className="flex cursor-pointer items-center gap-2 text-[11px] text-[var(--text-primary)]">
                        <input
                          type="checkbox"
                          checked={gaUse2Opt}
                          onChange={(e) => setGaUse2Opt(e.target.checked)}
                          className="h-3.5 w-3.5 accent-[var(--accent-gold)]"
                        />
                        Memetic 2-Opt Elite Polish
                      </label>
                    </>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : null}

          {selectedIds.length < 3 ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-[var(--radius-sm)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-2.5 py-2 text-xs text-[var(--status-error)]"
            >
              <AlertCircle aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>Select at least 3 governorates to form a valid TSP tour.</span>
            </div>
          ) : null}

          <button
            type="button"
            disabled={!canGenerate}
            onClick={() => void runGeneration()}
            className="inline-flex w-full cursor-pointer items-center justify-center gap-2 rounded-[var(--radius-sm)] bg-[var(--accent-gold)] px-3 py-2 text-xs font-bold text-[#070B14] transition-colors hover:bg-[var(--accent-gold-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play aria-hidden="true" className="h-3.5 w-3.5" />
            <span>{isLoading ? "Generating…" : "Generate Tours & Solve Best"}</span>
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
              onClick={() => void runGeneration()}
              className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--status-error)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--bg-surface)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Retry
            </button>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiMetricCard
            title="Best Tour Length"
            value={response ? formatKm(response.stats.shortest_km) : "—"}
            unit={response ? "km" : undefined}
            subtitle={response ? response.best_tour.label : "Run solver to measure"}
            accent="gold"
            icon={<Route className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Mean Batch Distance"
            value={response ? formatKm(response.stats.average_km) : "—"}
            unit={response ? "km" : undefined}
            subtitle={
              response ? `Longest ${formatKm(response.stats.longest_km)} km` : "Across batch trials"
            }
            accent="teal"
            icon={<Sparkles className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Improvement vs. Random"
            value={response ? response.improvement_vs_random_pct.toFixed(1) : "—"}
            unit={response ? "%" : undefined}
            subtitle={
              response ? "Reduction over random baseline" : "Haversine geodesic gain"
            }
            accent="optimal"
            icon={<TrendingDown className="h-4 w-4" />}
          />
          <KpiMetricCard
            title="Solver Runtime"
            value={response ? formatMs(response.stats.total_time_ms) : "—"}
            unit={response ? "ms" : undefined}
            subtitle={
              response ? `${formatMs(response.stats.avg_time_ms)} ms avg / tour` : "Batch latency"
            }
            accent="default"
            icon={<Timer className="h-4 w-4" />}
          />
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="flex min-w-0 flex-col gap-3">
            {response?.algorithm === "random" ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">
                  Overlaying Best Heuristic (
                  <span className="font-mono-num font-semibold text-[var(--accent-teal)]">
                    {formatKm(response.best_heuristic_tour.distance_km)} km
                  </span>
                  ) against random sample
                </span>
                <label className="flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={showHeuristicOverlay}
                    onChange={(e) => setShowHeuristicOverlay(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[var(--accent-teal)]"
                  />
                  Show Heuristic Comparison
                </label>
              </div>
            ) : null}

            {canCompareToBest ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">
                  Comparing Tour #{activeTour?.rank} against{" "}
                  <span className="font-mono-num font-semibold text-[var(--accent-teal)]">
                    #1 Best ({formatKm(response?.best_tour.distance_km ?? 0)} km)
                  </span>
                </span>
                <label className="flex cursor-pointer items-center gap-1.5 text-xs font-medium text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={showBestGhost}
                    onChange={(e) => setShowBestGhost(e.target.checked)}
                    className="h-3.5 w-3.5 accent-[var(--accent-teal)]"
                  />
                  Ghost #1 Overlay
                </label>
              </div>
            ) : null}

            {canPlayback && currentPlaybackFrame ? (
              <div
                aria-label="Optimization playback controls"
                className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label="Previous optimization step"
                    disabled={clampedPlaybackIdx <= 0}
                    onClick={() => {
                      setIsPlaying(false);
                      setPlaybackIdx((prev) => Math.max(0, prev - 1));
                    }}
                    className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <SkipBack aria-hidden="true" className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label={isPlaying ? "Pause optimization replay" : "Play optimization replay"}
                    onClick={handleTogglePlayback}
                    className="inline-flex h-7 cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] bg-[var(--accent-gold)] px-2.5 text-[11px] font-bold text-[#070B14] transition-colors hover:bg-[var(--accent-gold-hover)]"
                  >
                    {isPlaying ? (
                      <Pause aria-hidden="true" className="h-3.5 w-3.5" />
                    ) : (
                      <Play aria-hidden="true" className="h-3.5 w-3.5" />
                    )}
                    <span>{isPlaying ? "Pause" : "Replay"}</span>
                  </button>
                  <button
                    type="button"
                    aria-label="Next optimization step"
                    disabled={clampedPlaybackIdx >= playbackFrames.length - 1}
                    onClick={() => {
                      setIsPlaying(false);
                      setPlaybackIdx((prev) => Math.min(playbackFrames.length - 1, prev + 1));
                    }}
                    className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <SkipForward aria-hidden="true" className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Playback speed ${playbackSpeed}x`}
                    onClick={() => setSpeedIdx((prev) => (prev + 1) % PLAYBACK_SPEEDS.length)}
                    className="font-mono-num h-7 cursor-pointer rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 text-[11px] font-semibold text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                  >
                    {playbackSpeed}x
                  </button>
                </div>

                <div className="flex min-w-[140px] flex-1 items-center gap-2">
                  <input
                    type="range"
                    aria-label="Optimization playback step"
                    min={0}
                    max={playbackFrames.length - 1}
                    value={clampedPlaybackIdx}
                    onChange={(e) => {
                      setIsPlaying(false);
                      setPlaybackIdx(Number(e.target.value));
                    }}
                    className="w-full cursor-pointer accent-[var(--accent-gold)]"
                  />
                </div>

                <div className="flex items-center gap-2 text-[11px]">
                  <span className="font-mono-num rounded bg-[var(--bg-elevated)] px-1.5 py-0.5 font-semibold text-[var(--accent-gold)]">
                    {formatKm(currentPlaybackFrame.distance_km)} km
                  </span>
                  <span className="font-mono-num text-[var(--text-secondary)]">
                    {clampedPlaybackIdx + 1}/{playbackFrames.length}
                    {currentPlaybackFrame.note ? ` · ${currentPlaybackFrame.note}` : ""}
                  </span>
                </div>
              </div>
            ) : null}

            <EgyptMap
              cities={governorates}
              selectedIds={selectedIds}
              homeId={homeId}
              primaryRoute={displayedPrimaryRoute}
              secondaryRoute={secondaryRoute}
              primaryLabel={displayedPrimaryLabel}
              secondaryLabel={secondaryLabel}
              geoJson={geoJson}
              theme={theme}
              onCityClick={(city) => onToggleCity(city.id)}
              className="min-h-[440px]"
            />
          </div>

          <div className="surface-card flex min-w-0 flex-col gap-3 p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                Ranked Tours
              </h2>
              {response ? (
                <span className="font-mono-num rounded bg-[var(--bg-elevated)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                  {response.tours.length} tours
                </span>
              ) : null}
            </div>

            <div className="max-h-[300px] overflow-y-auto pr-1">
              <TourRankList
                tours={response?.tours ?? []}
                selectedRank={activeTour?.rank ?? null}
                cityLookup={cityLookup}
                isLoading={isLoading}
                onSelectTour={(tour) => {
                  setIsPlaying(false);
                  setSelectedRank(tour.rank);
                }}
              />
            </div>

            {activeTour ? (
              <div className="flex flex-col gap-2 border-t border-[var(--border-subtle)] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <h3 className="m-0 text-xs font-bold text-[var(--text-primary)]">
                      Closed-Loop Stop Sequence
                    </h3>
                    {isViewingBestRank && bestLegs.length > 0 ? (
                      <div className="inline-flex rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[10px]">
                        <button
                          type="button"
                          onClick={() => setItineraryTab("stops")}
                          className={`cursor-pointer rounded px-1.5 py-0.5 font-semibold ${
                            itineraryTab === "stops"
                              ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                              : "bg-transparent text-[var(--text-muted)]"
                          }`}
                        >
                          Stops
                        </button>
                        <button
                          type="button"
                          onClick={() => setItineraryTab("legs")}
                          className={`cursor-pointer rounded px-1.5 py-0.5 font-semibold ${
                            itineraryTab === "legs"
                              ? "bg-[var(--bg-surface)] text-[var(--text-primary)]"
                              : "bg-transparent text-[var(--text-muted)]"
                          }`}
                        >
                          Legs ({bestLegs.length})
                        </button>
                      </div>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleCopyItinerary()}
                      className="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-hover)]"
                    >
                      {copied ? (
                        <Check aria-hidden="true" className="h-3 w-3 text-[var(--status-optimal)]" />
                      ) : (
                        <Copy aria-hidden="true" className="h-3 w-3 text-[var(--accent-teal)]" />
                      )}
                      <span>{copied ? "Copied" : "Copy Itinerary"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleExportCsv}
                      aria-label="Export itinerary CSV"
                      className="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    >
                      <FileSpreadsheet aria-hidden="true" className="h-3 w-3" />
                      <span>CSV</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleExportJson}
                      aria-label="Export itinerary JSON"
                      className="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    >
                      <Download aria-hidden="true" className="h-3 w-3" />
                      <span>JSON</span>
                    </button>
                  </div>
                </div>

                {itineraryTab === "legs" && isViewingBestRank && bestLegs.length > 0 ? (
                  <ol className="m-0 flex max-h-32 list-none flex-col gap-1 overflow-y-auto p-0 text-[11px]">
                    {bestLegs.map((leg) => {
                      const isLongest = leg.index === longestLegIdx;
                      return (
                        <li
                          key={leg.index}
                          className={`flex items-center justify-between gap-2 rounded border px-2 py-1 ${
                            isLongest
                              ? "border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]"
                              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                          }`}
                        >
                          <span className="truncate text-[var(--text-secondary)]">
                            <span className="font-mono-num mr-1.5 font-bold text-[var(--accent-gold)]">
                              {leg.index}.
                            </span>
                            {leg.from_capital} → {leg.to_capital}
                          </span>
                          <span className="font-mono-num shrink-0 font-semibold text-[var(--text-primary)]">
                            {formatKm(leg.distance_km)} km
                          </span>
                        </li>
                      );
                    })}
                  </ol>
                ) : (
                  <ol className="m-0 flex max-h-28 list-none flex-wrap gap-1 overflow-y-auto p-0 text-[11px]">
                    {itineraryNames.map((stopName, idx) => (
                      <li
                        key={`${stopName}-${idx}`}
                        className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-0.5 text-[var(--text-secondary)]"
                      >
                        <span className="font-mono-num text-[10px] font-bold text-[var(--accent-gold)]">
                          {idx + 1}
                        </span>
                        <span>{stopName}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            ) : null}
          </div>
        </div>

        {response ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="surface-card flex min-w-0 flex-col gap-2 p-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                  Batch Distance Distribution
                </h2>
                <span className="font-mono-num text-xs text-[var(--text-muted)]">
                  Best {formatKm(response.stats.shortest_km)} km
                </span>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={batchChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.grid} />
                    <XAxis dataKey="name" stroke={chartTheme.axis} tick={{ fontSize: 11 }} />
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
                      {batchChartData.map((entry) => (
                        <Cell
                          key={entry.name}
                          fill={entry.rank === activeTour?.rank ? chartTheme.gold : chartTheme.teal}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="surface-card flex min-w-0 flex-col gap-2 p-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="m-0 text-sm font-bold text-[var(--text-primary)]">
                  Solver Convergence Trace
                </h2>
                <span className="font-mono-num text-xs text-[var(--text-muted)]">
                  {response.convergence_history.length} checkpoints
                </span>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={response.convergence_history}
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
                    <Area
                      type="monotone"
                      dataKey="distance_km"
                      name="Tour Distance (km)"
                      stroke={chartTheme.gold}
                      fill={chartTheme.gold}
                      fillOpacity={0.18}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
