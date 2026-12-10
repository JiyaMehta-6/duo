/**
 * Wire types for the analytics endpoints (Phase 3).
 *
 * These mirror `backend/app/schemas/analytics.py` exactly; `null` always
 * means "undefined, not zero" (e.g. a ratio with no denominator).
 */

export type Granularity = "day" | "week" | "month";
export type MetricUnit = "currency" | "ratio" | "count";
export type MetricKind = "flow" | "stock" | "derived";
export type BusinessModel = "b2b" | "b2c";

export interface MetricInfo {
  key: string;
  label: string;
  description: string;
  formula: string;
  unit: MetricUnit;
  category: string;
  kind: MetricKind;
}

export interface MetricCatalog {
  business_model: BusinessModel;
  dimensions: string[];
  metrics: MetricInfo[];
}

/** Inclusive date range, ISO `YYYY-MM-DD` on both sides. */
export interface DateRange {
  from: string;
  to: string;
}

export interface SeriesPoint {
  period: string;
  value: number | null;
}

export interface SeriesStats {
  count: number;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  p90: number | null;
  stddev: number | null;
}

export interface Comparison {
  previous_total: number | null;
  change: number | null;
  change_pct: number | null;
}

export interface BreakdownItem {
  key: string;
  value: number | null;
}

export interface MetricSeries {
  metric: MetricInfo;
  range: DateRange;
  granularity: Granularity;
  points: SeriesPoint[];
  total: number | null;
  stats: SeriesStats;
  comparison: Comparison | null;
  breakdown: BreakdownItem[] | null;
  moving_average: SeriesPoint[] | null;
}

export interface ScorecardItem {
  key: string;
  label: string;
  unit: MetricUnit;
  value: number | null;
  previous: number | null;
  change: number | null;
  change_pct: number | null;
}

export interface Scorecard {
  range: DateRange;
  items: ScorecardItem[];
}

/** One P&L / MRR-waterfall line with its previous-period comparison. */
export interface PnlRow {
  key: string;
  label: string;
  unit: MetricUnit;
  value: number | null;
  previous: number | null;
  change: number | null;
  change_pct: number | null;
}

export interface Pnl {
  business_model: BusinessModel;
  range: DateRange;
  rows: PnlRow[];
}

/** One row of a ranked contribution report (product, account, …). */
export interface RankedItem {
  key: string;
  label: string;
  value: number;
  share: number;
}

export interface RankedReport {
  range: DateRange;
  total: number;
  items: RankedItem[];
}

export type ExportReport = "scorecard" | "pnl" | "series";
