/** Compact summary card displaying one formatted KPI metric and optional unit/subtitle. */

import type { ReactNode } from "react";

export type KpiAccent = "default" | "gold" | "teal" | "optimal" | "error" | "sa" | "hc";

export interface KpiMetricCardProps {
  title: string;
  value: string;
  unit?: string;
  subtitle?: string;
  accent?: KpiAccent;
  icon?: ReactNode;
  className?: string;
}

const ACCENT_DOT_COLORS: Record<KpiAccent, string> = {
  default: "var(--text-muted)",
  gold: "var(--accent-gold)",
  teal: "var(--accent-teal)",
  optimal: "var(--status-optimal)",
  error: "var(--status-error)",
  sa: "var(--algo-sa)",
  hc: "var(--algo-hc)",
};

const ACCENT_VALUE_COLORS: Record<KpiAccent, string> = {
  default: "var(--text-primary)",
  gold: "var(--accent-gold)",
  teal: "var(--accent-teal)",
  optimal: "var(--status-optimal)",
  error: "var(--status-error)",
  sa: "var(--algo-sa)",
  hc: "var(--algo-hc)",
};

export function KpiMetricCard({
  title,
  value,
  unit,
  subtitle,
  accent = "default",
  icon,
  className = "",
}: KpiMetricCardProps) {
  const ariaLabel = `${title}: ${value}${unit ? ` ${unit}` : ""}`;

  return (
    <article
      aria-label={ariaLabel}
      className={`elevated-card flex flex-col gap-1.5 px-3.5 py-2.5 transition-colors duration-150 ${className}`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <span
            aria-hidden="true"
            className="h-2 w-2 shrink-0 rounded-full"
            style={{ backgroundColor: ACCENT_DOT_COLORS[accent] }}
          />
          <span className="truncate text-xs font-medium text-[var(--text-secondary)]">
            {title}
          </span>
        </div>
        {icon ? (
          <span aria-hidden="true" className="shrink-0 text-[var(--text-muted)]">
            {icon}
          </span>
        ) : null}
      </div>

      <div className="flex items-baseline gap-1.5">
        <span
          className="font-mono-num text-xl font-bold tracking-tight"
          style={{ color: ACCENT_VALUE_COLORS[accent] }}
        >
          {value}
        </span>
        {unit ? (
          <span className="font-mono-num text-xs font-medium text-[var(--text-muted)]">
            {unit}
          </span>
        ) : null}
      </div>

      {subtitle ? (
        <p className="m-0 truncate text-xs text-[var(--text-secondary)]">{subtitle}</p>
      ) : null}
    </article>
  );
}
