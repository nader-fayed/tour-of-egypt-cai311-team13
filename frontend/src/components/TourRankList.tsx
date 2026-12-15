/**
 * Clickable ranked list of K generated tours showing rank badge, distance,
 * percentage gap vs. the shortest tour in the batch, and solver runtime.
 */

import { Award, Clock, Route } from "lucide-react";
import type { GeneratedTourItem, Governorate } from "../types/tour";

export interface TourRankListProps {
  tours: GeneratedTourItem[];
  selectedRank?: number | null;
  cityLookup?: Record<string, Governorate>;
  isLoading?: boolean;
  onSelectTour: (tour: GeneratedTourItem) => void;
}

function formatRouteSummary(
  tourIds: string[],
  cityLookup?: Record<string, Governorate>,
): string {
  const nameOf = (id: string) => cityLookup?.[id]?.capital ?? cityLookup?.[id]?.governorate ?? id;
  if (tourIds.length <= 5) {
    return tourIds.map(nameOf).join(" → ");
  }
  const head = tourIds.slice(0, 3).map(nameOf).join(" → ");
  const tail = nameOf(tourIds[tourIds.length - 1]);
  return `${head} → … (${tourIds.length - 1} legs) → ${tail}`;
}

export function TourRankList({
  tours,
  selectedRank,
  cityLookup,
  isLoading = false,
  onSelectTour,
}: TourRankListProps) {
  if (isLoading) {
    return (
      <div
        aria-label="Loading tours"
        className="flex flex-col gap-2"
        role="status"
      >
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="h-16 animate-pulse rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
          />
        ))}
      </div>
    );
  }

  if (tours.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 py-6 text-center">
        <Route aria-hidden="true" className="h-5 w-5 text-[var(--text-muted)]" />
        <p className="m-0 text-xs font-medium text-[var(--text-secondary)]">
          No tours generated yet.
        </p>
        <p className="m-0 text-[11px] text-[var(--text-muted)]">
          Select at least 3 governorates and run the tour planner to inspect ranked routes.
        </p>
      </div>
    );
  }

  return (
    <ul
      className="m-0 flex list-none flex-col gap-2 p-0"
      aria-label="Ranked tours"
    >
      {tours.map((tour) => {
        const isBest = tour.rank === 1;
        const isSelected = selectedRank === tour.rank;
        const routePreview = formatRouteSummary(tour.tour_ids, cityLookup);

        const cardStyle = isSelected
          ? "border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]"
          : isBest
            ? "border-[var(--accent-teal)] bg-[var(--accent-teal-soft)]"
            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)]";

        return (
          <li key={`${tour.rank}-${tour.algorithm}`}>
            <button
              type="button"
              onClick={() => onSelectTour(tour)}
              aria-pressed={isSelected}
              aria-label={`Tour #${tour.rank}, ${tour.distance_km.toFixed(1)} km`}
              className={`flex w-full cursor-pointer flex-col gap-1 rounded-[var(--radius-sm)] border px-3 py-2 text-left transition-colors duration-150 ${cardStyle}`}
            >
              <div className="flex w-full items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  {isBest ? (
                    <span className="inline-flex items-center gap-1 rounded bg-[var(--accent-gold)] px-1.5 py-0.5 text-[11px] font-bold text-[#070B14]">
                      <Award aria-hidden="true" className="h-3 w-3" />
                      #1 Best
                    </span>
                  ) : (
                    <span className="text-xs font-semibold text-[var(--text-secondary)]">
                      Tour #{tour.rank}
                    </span>
                  )}
                  <span className="text-[11px] text-[var(--text-muted)]">{tour.label}</span>
                </div>

                <span className="font-mono-num text-xs font-bold text-[var(--text-primary)]">
                  {tour.distance_km.toFixed(1)} km
                </span>
              </div>

              <div className="flex w-full items-center justify-between gap-2 text-[11px]">
                <span className="truncate text-[var(--text-secondary)]">{routePreview}</span>
                <div className="font-mono-num flex shrink-0 items-center gap-2 text-[var(--text-muted)]">
                  <span>
                    {tour.gap_vs_best_pct === 0
                      ? "0.00%"
                      : `+${tour.gap_vs_best_pct.toFixed(2)}%`}
                  </span>
                  <span className="inline-flex items-center gap-0.5">
                    <Clock aria-hidden="true" className="h-3 w-3" />
                    {tour.runtime_ms.toFixed(1)} ms
                  </span>
                </div>
              </div>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
