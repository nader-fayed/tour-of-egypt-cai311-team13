/**
 * Numeric formatting, safe query-input parsers, and chart theme helpers.
 */

import type { CSSProperties } from "react";
import type { ThemeMode } from "../types/tour";

/** Format a tour distance in km with fixed decimal places and thousands separators. */
export function formatKm(val: number, decimals = 1): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

/** Format solver latency in milliseconds. */
export function formatMs(val: number, decimals = 1): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

/** Format integer evaluation and cycle counts with thousands commas. */
export function formatInt(val: number): string {
  return new Intl.NumberFormat("en-US").format(val);
}

/** Parse a user-entered RNG seed, returning null when blank or non-numeric. */
export function parseOptionalSeed(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const parsed = Number.parseInt(trimmed, 10);
  return Number.isFinite(parsed) ? parsed : null;
}

/** Parse an integer input and clamp it inside [min, max], using fallback if invalid. */
export function parseClampedInt(
  raw: string,
  min: number,
  max: number,
  fallback: number,
): number {
  const parsed = Number.parseInt(raw.trim(), 10);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}

export interface ChartTheme {
  isDark: boolean;
  gold: string;
  teal: string;
  sa: string;
  hc: string;
  beam: string;
  optimal: string;
  error: string;
  grid: string;
  axis: string;
  tooltipContentStyle: CSSProperties;
  tooltipItemStyle: CSSProperties;
  tooltipLabelStyle: CSSProperties;
  barCursor: { fill: string };
}

export function getChartTheme(theme: ThemeMode): ChartTheme {
  const isDark = theme === "dark";
  return {
    isDark,
    gold: isDark ? "#F59E0B" : "#D97706",
    teal: isDark ? "#2DD4BF" : "#0F766E",
    sa: isDark ? "#F97316" : "#EA580C",
    hc: isDark ? "#38BDF8" : "#0284C7",
    beam: isDark ? "#84CC16" : "#4D7C0F",
    optimal: isDark ? "#10B981" : "#047857",
    error: isDark ? "#EF4444" : "#B91C1C",
    grid: isDark ? "#1E293B" : "#E2D9C8",
    axis: isDark ? "#94A3B8" : "#475569",
    tooltipContentStyle: {
      backgroundColor: "var(--bg-elevated)",
      border: "1px solid var(--border-subtle)",
      borderRadius: "6px",
      fontSize: "12px",
      color: "var(--text-primary)",
    },
    tooltipItemStyle: { color: "var(--text-primary)" },
    tooltipLabelStyle: { color: "var(--text-primary)" },
    barCursor: {
      fill: isDark ? "rgba(255, 255, 255, 0.06)" : "rgba(15, 23, 42, 0.06)",
    },
  };
}
