/**
 * Searchable checklist for toggling which governorates belong to a tour,
 * filtering by geographic region, and designating the Start Hub city.
 */

import { useMemo, useState } from "react";
import { AlertTriangle, Compass, Search, X } from "lucide-react";
import type { Governorate } from "../types/tour";

export interface GovernorateSelectorProps {
  governorates: Governorate[];
  selectedIds: string[];
  homeId: string;
  maxSelectableNotice?: number;
  onToggleCity: (id: string) => void;
  onSetHome: (id: string) => void;
  onSelectMany: (ids: string[]) => void;
}

const REGION_ORDER = [
  "Greater Cairo",
  "Coast & Delta",
  "Canal",
  "Frontier & Sinai",
  "Upper Egypt",
] as const;

export function GovernorateSelector({
  governorates,
  selectedIds,
  homeId,
  maxSelectableNotice,
  onToggleCity,
  onSetHome,
  onSelectMany,
}: GovernorateSelectorProps) {
  const [query, setQuery] = useState("");

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  // Derive ordered region chips dynamically so custom CSV regions appear automatically.
  const availableRegions = useMemo(() => {
    const present = new Set(governorates.map((g) => g.region));
    const ordered = REGION_ORDER.filter((region) => present.has(region));
    const extras = Array.from(present).filter(
      (region) => !REGION_ORDER.includes(region as (typeof REGION_ORDER)[number]),
    );
    return [...ordered, ...extras];
  }, [governorates]);

  // Mark a region chip active only when selectedIds matches that region's exact city set.
  const activeRegion = useMemo(() => {
    if (governorates.length > 0 && selectedIds.length === governorates.length) {
      return "All";
    }
    for (const region of availableRegions) {
      const regionIds = governorates.filter((g) => g.region === region).map((g) => g.id);
      if (
        regionIds.length > 0 &&
        regionIds.length === selectedIds.length &&
        regionIds.every((id) => selectedSet.has(id))
      ) {
        return region;
      }
    }
    return null;
  }, [governorates, availableRegions, selectedIds.length, selectedSet]);

  const filteredGovernorates = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return governorates;
    return governorates.filter(
      (gov) =>
        gov.governorate.toLowerCase().includes(q) ||
        gov.capital.toLowerCase().includes(q) ||
        gov.region.toLowerCase().includes(q),
    );
  }, [governorates, query]);

  const exceedsNoticeLimit =
    typeof maxSelectableNotice === "number" && selectedIds.length > maxSelectableNotice;

  const handleRegionSelect = (region: string) => {
    if (region === "All") {
      onSelectMany(governorates.map((g) => g.id));
      return;
    }
    const regionIds = governorates.filter((g) => g.region === region).map((g) => g.id);
    onSelectMany(regionIds);
  };

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono-num text-xs font-medium text-[var(--text-secondary)]">
          {selectedIds.length} / {governorates.length} selected
        </span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelectMany(governorates.map((g) => g.id))}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-xs font-medium text-[var(--text-primary)] transition-colors hover:bg-[var(--bg-hover)]"
          >
            {governorates.length === 27 ? "Select 27" : "Select All"}
          </button>
          <button
            type="button"
            onClick={() => onSelectMany(homeId ? [homeId] : [])}
            className="cursor-pointer rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-transparent px-2 py-1 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          >
            Clear
          </button>
        </div>
      </div>

      {typeof maxSelectableNotice === "number" ? (
        <div
          role={exceedsNoticeLimit ? "alert" : "status"}
          className={`flex items-center gap-2 rounded-[var(--radius-sm)] border px-2.5 py-1.5 text-xs ${
            exceedsNoticeLimit
              ? "border-[var(--status-error)] bg-[var(--status-error-soft)] text-[var(--status-error)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
          }`}
        >
          <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
          <span>
            Max {maxSelectableNotice} cities allowed for exact Brute Force ({selectedIds.length}{" "}
            active).
          </span>
        </div>
      ) : null}

      <div className="relative">
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]"
        />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search governorate or capital..."
          aria-label="Search governorates"
          className="w-full rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] py-1.5 pr-7 pl-8 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
        />
        {query ? (
          <button
            type="button"
            onClick={() => setQuery("")}
            aria-label="Clear search"
            className="cursor-pointer absolute top-1/2 right-1 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X aria-hidden="true" className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by region">
        <button
          type="button"
          onClick={() => handleRegionSelect("All")}
          aria-pressed={activeRegion === "All"}
          className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
            activeRegion === "All"
              ? "border-[var(--accent-teal)] bg-[var(--accent-teal-soft)] text-[var(--accent-teal)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
          }`}
        >
          All
        </button>
        {availableRegions.map((region) => {
          const isActive = activeRegion === region;
          return (
            <button
              key={region}
              type="button"
              onClick={() => handleRegionSelect(region)}
              aria-pressed={isActive}
              className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                isActive
                  ? "border-[var(--accent-teal)] bg-[var(--accent-teal-soft)] text-[var(--accent-teal)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              {region}
            </button>
          );
        })}
      </div>

      <ul className="m-0 flex max-h-72 list-none flex-col gap-1.5 overflow-y-auto p-0 pr-1">
        {filteredGovernorates.length === 0 ? (
          <li className="rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-4 text-center text-xs text-[var(--text-muted)]">
            No matching governorates found.
          </li>
        ) : (
          filteredGovernorates.map((gov) => {
            const isHome = gov.id === homeId;
            const isSelected = selectedSet.has(gov.id);
            const rowClasses = isHome
              ? "border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]"
              : isSelected
                ? "border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-surface)] opacity-80";

            return (
              <li
                key={gov.id}
                className={`flex items-center justify-between gap-2 rounded-[var(--radius-sm)] border px-2.5 py-1.5 transition-colors ${rowClasses}`}
              >
                <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={isSelected}
                    onChange={() => onToggleCity(gov.id)}
                    aria-label={`Toggle ${gov.governorate}`}
                    className="h-3.5 w-3.5 shrink-0 accent-[var(--accent-teal)]"
                  />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="flex items-center gap-1.5">
                      {isSelected && !isHome ? (
                        <span
                          aria-hidden="true"
                          className="h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent-teal)]"
                        />
                      ) : null}
                      <span className="truncate text-xs font-semibold text-[var(--text-primary)]">
                        {gov.governorate}
                      </span>
                      {gov.capital !== gov.governorate ? (
                        <span className="truncate text-[11px] text-[var(--text-secondary)]">
                          ({gov.capital})
                        </span>
                      ) : null}
                    </span>
                    <span className="flex items-center gap-2 text-[11px] text-[var(--text-muted)]">
                      <span className="truncate">{gov.region}</span>
                      <span className="font-mono-num shrink-0">
                        {gov.latitude.toFixed(2)}, {gov.longitude.toFixed(2)}
                      </span>
                    </span>
                  </span>
                </label>

                <button
                  type="button"
                  onClick={() => onSetHome(gov.id)}
                  aria-label={
                    isHome ? `${gov.governorate} is Start Hub` : `Set ${gov.governorate} as Start Hub`
                  }
                  aria-pressed={isHome}
                  className={`flex shrink-0 cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border px-2 py-1 text-[11px] font-semibold transition-colors ${
                    isHome
                      ? "border-[var(--accent-gold)] bg-[var(--accent-gold)] text-[#070B14]"
                      : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <Compass aria-hidden="true" className="h-3 w-3" />
                  <span>{isHome ? "Start Hub" : "Hub"}</span>
                </button>
              </li>
            );
          })
        )}
      </ul>
    </div>
  );
}
