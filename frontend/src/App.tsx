/**
 * Root workspace shell for Tour of Egypt.
 * Holds shared dataset state (active governorates, selected subset, home city,
 * optional GeoJSON polygons), theme persistence, CSV upload drawer controls, and
 * keyboard-accessible tab switching across the three analysis views.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent } from "react";
import {
  AlertCircle,
  Compass,
  Database,
  Moon,
  RotateCcw,
  Sun,
  Upload,
  X,
} from "lucide-react";
import {
  ApiError,
  fetchEgyptGeoJson,
  fetchGovernorates,
  resetGovernorates,
  uploadGovernoratesCsv,
} from "./lib/api";
import type { GeoJSONFeatureCollection, Governorate, ThemeMode } from "./types/tour";
import { AlgorithmArenaView } from "./views/AlgorithmArenaView";
import { BruteForceLabView } from "./views/BruteForceLabView";
import { TourPlannerView } from "./views/TourPlannerView";

type TabId = "planner" | "arena" | "brute-force";

const THEME_STORAGE_KEY = "tour-of-egypt-theme";

const TABS: { id: TabId; label: string }[] = [
  { id: "planner", label: "Tour Planner" },
  { id: "arena", label: "Algorithm Arena" },
  { id: "brute-force", label: "Brute Force Lab" },
];

function readStoredTheme(): ThemeMode {
  try {
    if (typeof window !== "undefined" && typeof window.localStorage?.getItem === "function") {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === "light" || saved === "dark") {
        return saved;
      }
    }
  } catch {
    // Ignore storage access errors
  }
  return "dark";
}

function writeStoredTheme(theme: ThemeMode): void {
  try {
    if (typeof window !== "undefined" && typeof window.localStorage?.setItem === "function") {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    }
  } catch {
    // Ignore storage access errors
  }
}

/** Pick Cairo as default anchor city when present, falling back to row 0 on custom CSVs. */
function resolveDefaultHome(list: Governorate[]): string {
  const cairo = list.find((g) => g.id === "cairo");
  return cairo ? cairo.id : (list[0]?.id ?? "");
}

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(readStoredTheme);
  const [activeTab, setActiveTab] = useState<TabId>("planner");
  const [governorates, setGovernorates] = useState<Governorate[]>([]);
  const [datasetSource, setDatasetSource] = useState<string>("default");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [homeId, setHomeId] = useState<string>("");
  const [geoJson, setGeoJson] = useState<GeoJSONFeatureCollection | null>(null);
  const [isLoadingDataset, setIsLoadingDataset] = useState<boolean>(true);
  const [datasetError, setDatasetError] = useState<string | null>(null);

  const [csvDrawerOpen, setCsvDrawerOpen] = useState<boolean>(false);
  const [csvBusy, setCsvBusy] = useState<boolean>(false);
  const [csvError, setCsvError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const uploadCsvBtnRef = useRef<HTMLButtonElement | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  // Sequence counter cancels stale async bootstrap fetches after unmounts or CSV swaps.
  const bootstrapRequestIdRef = useRef<number>(0);
  const isMountedRef = useRef<boolean>(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      bootstrapRequestIdRef.current += 1;
    };
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    writeStoredTheme(theme);
  }, [theme]);

  const applyDataset = useCallback((list: Governorate[], source: string) => {
    setGovernorates(list);
    setDatasetSource(source);
    setSelectedIds(list.map((g) => g.id));
    setHomeId(resolveDefaultHome(list));
  }, []);

  const loadInitialData = useCallback(async () => {
    const reqId = ++bootstrapRequestIdRef.current;
    setIsLoadingDataset(true);
    setDatasetError(null);
    try {
      const [govRes, geoRes] = await Promise.all([
        fetchGovernorates(),
        fetchEgyptGeoJson().catch(() => null),
      ]);
      if (!isMountedRef.current || bootstrapRequestIdRef.current !== reqId) return;
      applyDataset(govRes.governorates, govRes.source);
      if (geoRes) {
        setGeoJson(geoRes);
      }
    } catch (err) {
      if (!isMountedRef.current || bootstrapRequestIdRef.current !== reqId) return;
      const message =
        err instanceof ApiError
          ? err.detail
          : "Unable to load governorate dataset from backend API.";
      setDatasetError(message);
    } finally {
      if (isMountedRef.current && bootstrapRequestIdRef.current === reqId) {
        setIsLoadingDataset(false);
      }
    }
  }, [applyDataset]);

  useEffect(() => {
    void loadInitialData();
  }, [loadInitialData]);

  const closeCsvDrawer = useCallback(() => {
    setCsvDrawerOpen(false);
    uploadCsvBtnRef.current?.focus();
  }, []);

  // Keep the Start Hub selected at all times so a route always has an anchor.
  const handleToggleCity = useCallback(
    (id: string) => {
      setSelectedIds((prev) => {
        if (prev.includes(id)) {
          if (id === homeId) {
            return prev;
          }
          return prev.filter((item) => item !== id);
        }
        return [...prev, id];
      });
    },
    [homeId],
  );

  // Promoting a city to Start Hub automatically includes it in the active subset.
  const handleSetHome = useCallback((id: string) => {
    setHomeId(id);
    setSelectedIds((prev) => (prev.includes(id) ? prev : [id, ...prev]));
  }, []);

  const handleSelectMany = useCallback(
    (ids: string[]) => {
      setSelectedIds(ids);
      if (ids.length > 0 && homeId && !ids.includes(homeId)) {
        setHomeId(ids[0]);
      }
    },
    [homeId],
  );

  const handleCsvFileChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    bootstrapRequestIdRef.current += 1;
    setCsvBusy(true);
    setCsvError(null);

    try {
      const res = await uploadGovernoratesCsv(file);
      if (!isMountedRef.current) return;
      applyDataset(res.governorates, res.source);
    } catch (err) {
      if (!isMountedRef.current) return;
      const message =
        err instanceof ApiError
          ? err.detail
          : "CSV upload failed. Verify required columns and coordinate bounds.";
      setCsvError(message);
    } finally {
      if (isMountedRef.current) {
        setCsvBusy(false);
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleResetDataset = async () => {
    bootstrapRequestIdRef.current += 1;
    setCsvBusy(true);
    setCsvError(null);
    try {
      const res = await resetGovernorates();
      if (!isMountedRef.current) return;
      applyDataset(res.governorates, res.source);
    } catch (err) {
      if (!isMountedRef.current) return;
      const message =
        err instanceof ApiError ? err.detail : "Unable to reset dataset to default 27 cities.";
      setCsvError(message);
    } finally {
      if (isMountedRef.current) {
        setCsvBusy(false);
      }
    }
  };

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    if (event.key === "ArrowRight") {
      event.preventDefault();
      const next = (index + 1) % TABS.length;
      setActiveTab(TABS[next].id);
      tabRefs.current[next]?.focus();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      const prev = (index - 1 + TABS.length) % TABS.length;
      setActiveTab(TABS[prev].id);
      tabRefs.current[prev]?.focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      setActiveTab(TABS[0].id);
      tabRefs.current[0]?.focus();
    } else if (event.key === "End") {
      event.preventDefault();
      const last = TABS.length - 1;
      setActiveTab(TABS[last].id);
      tabRefs.current[last]?.focus();
    }
  };

  const handleDrawerKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeCsvDrawer();
    }
  };

  const datasetBadgeLabel =
    datasetSource === "uploaded"
      ? `Uploaded CSV (${governorates.length})`
      : `${governorates.length} Governorates`;

  return (
    <div className="flex min-h-screen flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-[var(--radius-sm)] focus:bg-[var(--accent-gold)] focus:px-3 focus:py-1.5 focus:text-xs focus:font-bold focus:text-[#070B14]"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 lg:px-6">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <Compass aria-hidden="true" className="h-6 w-6 shrink-0 text-[var(--accent-gold)]" />
              <h1 className="m-0 text-base font-bold tracking-tight text-[var(--text-primary)] sm:text-lg">
                Tour of Egypt
              </h1>
            </div>
            <span className="font-mono-num inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-xs font-medium text-[var(--accent-teal)]">
              <Database aria-hidden="true" className="h-3 w-3" />
              <span>{isLoadingDataset ? "Loading…" : datasetBadgeLabel}</span>
            </span>
          </div>

          <div
            role="tablist"
            aria-label="Workspace views"
            className="flex flex-wrap items-center gap-1 rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-1"
          >
            {TABS.map((tab, index) => {
              const isSelected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  ref={(el) => {
                    tabRefs.current[index] = el;
                  }}
                  type="button"
                  role="tab"
                  id={`tab-${tab.id}`}
                  aria-selected={isSelected}
                  aria-controls={`panel-${tab.id}`}
                  tabIndex={isSelected ? 0 : -1}
                  onClick={() => setActiveTab(tab.id)}
                  onKeyDown={(e) => handleTabKeyDown(e, index)}
                  className={`cursor-pointer rounded-[var(--radius-sm)] px-3 py-1.5 text-xs font-semibold transition-colors ${
                    isSelected
                      ? "bg-[var(--accent-gold)] text-[#070B14]"
                      : "bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <button
              ref={uploadCsvBtnRef}
              type="button"
              aria-expanded={csvDrawerOpen}
              aria-controls="csv-upload-drawer"
              onClick={() => {
                setCsvError(null);
                setCsvDrawerOpen((prev) => !prev);
              }}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-semibold text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-hover)]"
            >
              <Upload aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent-teal)]" />
              <span>Upload CSV</span>
            </button>

            <button
              type="button"
              onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
              aria-label={theme === "dark" ? "Switch to Light theme" : "Switch to Dark theme"}
              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-hover)]"
            >
              {theme === "dark" ? (
                <Sun aria-hidden="true" className="h-4 w-4 text-[var(--accent-gold)]" />
              ) : (
                <Moon aria-hidden="true" className="h-4 w-4 text-[var(--accent-gold)]" />
              )}
            </button>
          </div>
        </div>

        {csvDrawerOpen ? (
          <div
            id="csv-upload-drawer"
            role="region"
            aria-label="Dataset CSV upload"
            onKeyDown={handleDrawerKeyDown}
            className="mx-auto mt-3 max-w-[1440px] rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <label
                  htmlFor="csv-upload-input"
                  className="text-xs font-semibold text-[var(--text-primary)]"
                >
                  Governorate CSV File
                </label>
                <input
                  ref={fileInputRef}
                  id="csv-upload-input"
                  name="csvFile"
                  type="file"
                  accept=".csv,text/csv"
                  disabled={csvBusy}
                  onChange={handleCsvFileChange}
                  className="text-xs text-[var(--text-secondary)] file:mr-2 file:cursor-pointer file:rounded-[var(--radius-sm)] file:border file:border-[var(--border-subtle)] file:bg-[var(--bg-surface)] file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-[var(--text-primary)]"
                />
                <span className="text-[11px] text-[var(--text-muted)]">
                  Required columns: governorate, capital, latitude, longitude (min 3 rows)
                </span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={csvBusy}
                  onClick={handleResetDataset}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-semibold text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-hover)] disabled:opacity-50"
                >
                  <RotateCcw aria-hidden="true" className="h-3.5 w-3.5 text-[var(--accent-gold)]" />
                  <span>Reset Default (27)</span>
                </button>
                <button
                  type="button"
                  aria-label="Close CSV upload panel"
                  onClick={closeCsvDrawer}
                  className="inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <X aria-hidden="true" className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {csvError ? (
              <div
                role="alert"
                className="mt-2 flex items-center gap-2 rounded-[var(--radius-sm)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-2.5 py-1.5 text-xs text-[var(--status-error)]"
              >
                <AlertCircle aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
                <span>{csvError}</span>
              </div>
            ) : null}
          </div>
        ) : null}
      </header>

      <main
        id="main-content"
        className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-4 lg:px-6"
      >
        {datasetError ? (
          <div
            role="alert"
            className="mb-4 flex items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--status-error)] bg-[var(--status-error-soft)] px-4 py-3 text-xs text-[var(--status-error)]"
          >
            <div className="flex items-center gap-2">
              <AlertCircle aria-hidden="true" className="h-4 w-4 shrink-0" />
              <span>{datasetError}</span>
            </div>
            <button
              type="button"
              disabled={isLoadingDataset}
              onClick={() => void loadInitialData()}
              className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--status-error)] px-3 py-1 text-xs font-semibold hover:bg-[var(--bg-surface)] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Retry
            </button>
          </div>
        ) : null}

        {isLoadingDataset ? (
          <div
            aria-label="Loading workspace…"
            role="status"
            className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_minmax(0,1fr)]"
          >
            <div className="h-96 animate-pulse rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]" />
            <div className="h-96 animate-pulse rounded-[var(--radius-md)] border border-[var(--border-subtle)] bg-[var(--bg-surface)]" />
          </div>
        ) : (
          <div
            role="tabpanel"
            id={`panel-${activeTab}`}
            aria-labelledby={`tab-${activeTab}`}
          >
            {activeTab === "planner" ? (
              <TourPlannerView
                governorates={governorates}
                selectedIds={selectedIds}
                homeId={homeId}
                geoJson={geoJson}
                theme={theme}
                onToggleCity={handleToggleCity}
                onSetHome={handleSetHome}
                onSelectMany={handleSelectMany}
              />
            ) : null}

            {activeTab === "arena" ? (
              <AlgorithmArenaView
                governorates={governorates}
                selectedIds={selectedIds}
                homeId={homeId}
                geoJson={geoJson}
                theme={theme}
                onToggleCity={handleToggleCity}
                onSetHome={handleSetHome}
                onSelectMany={handleSelectMany}
              />
            ) : null}

            {activeTab === "brute-force" ? (
              <BruteForceLabView
                governorates={governorates}
                selectedIds={selectedIds}
                homeId={homeId}
                geoJson={geoJson}
                theme={theme}
                onToggleCity={handleToggleCity}
                onSetHome={handleSetHome}
                onSelectMany={handleSelectMany}
              />
            ) : null}
          </div>
        )}
      </main>
    </div>
  );
}
