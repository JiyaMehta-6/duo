import { api } from "./api";
import type {
  ExportReport,
  Granularity,
  MetricCatalog,
  MetricSeries,
  Pnl,
  RankedReport,
  Scorecard,
} from "../types/analytics";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

/** Query parameters shared by the series and scorecard endpoints. */
export interface RangeParams {
  from?: string;
  to?: string;
}

export interface SeriesParams extends RangeParams {
  granularity?: Granularity;
  breakdown?: string;
  compare?: boolean;
  moving_average?: number;
}

function rangeQuery(params: RangeParams): string {
  const query = new URLSearchParams();
  if (params.from) query.set("from", params.from);
  if (params.to) query.set("to", params.to);
  return query.toString();
}

/** Every metric this workspace can compute, plus its dimensions. */
export function fetchMetricCatalog(workspaceId: number): Promise<MetricCatalog> {
  return api.get<MetricCatalog>(`${base(workspaceId)}/metrics`);
}

/** One metric over a range: zero-filled series, total, stats, comparison. */
export function fetchMetricSeries(
  workspaceId: number,
  key: string,
  params: SeriesParams = {},
): Promise<MetricSeries> {
  const query = new URLSearchParams(rangeQuery(params));
  if (params.granularity) query.set("granularity", params.granularity);
  if (params.breakdown) query.set("breakdown", params.breakdown);
  if (params.compare === false) query.set("compare", "false");
  if (params.moving_average) query.set("moving_average", String(params.moving_average));
  const suffix = query.toString();
  return api.get<MetricSeries>(
    `${base(workspaceId)}/metrics/${key}/series${suffix ? `?${suffix}` : ""}`,
  );
}

/**
 * Several metrics' totals versus the previous equal-length period — one round
 * trip for the Overview KPI strip. Without `keys` the backend returns the
 * default scorecard for the workspace's business model.
 */
export function fetchScorecard(
  workspaceId: number,
  params: RangeParams & { keys?: string[] } = {},
): Promise<Scorecard> {
  const query = new URLSearchParams(rangeQuery(params));
  if (params.keys?.length) query.set("keys", params.keys.join(","));
  const suffix = query.toString();
  return api.get<Scorecard>(`${base(workspaceId)}/scorecard${suffix ? `?${suffix}` : ""}`);
}

/** P&L statement (B2C) or MRR waterfall (B2B) over a range. */
export function fetchPnl(workspaceId: number, params: RangeParams = {}): Promise<Pnl> {
  const suffix = rangeQuery(params);
  return api.get<Pnl>(`${base(workspaceId)}/pnl${suffix ? `?${suffix}` : ""}`);
}

/** B2C: top products by line-level revenue. */
export function fetchRevenueByProduct(
  workspaceId: number,
  params: RangeParams & { limit?: number } = {},
): Promise<RankedReport> {
  const query = new URLSearchParams(rangeQuery(params));
  if (params.limit) query.set("limit", String(params.limit));
  const suffix = query.toString();
  return api.get<RankedReport>(
    `${base(workspaceId)}/revenue-by-product${suffix ? `?${suffix}` : ""}`,
  );
}

/** B2B: MRR concentration across accounts as of the range end. */
export function fetchMrrByAccount(
  workspaceId: number,
  params: RangeParams & { limit?: number } = {},
): Promise<RankedReport> {
  const query = new URLSearchParams(rangeQuery(params));
  if (params.limit) query.set("limit", String(params.limit));
  const suffix = query.toString();
  return api.get<RankedReport>(`${base(workspaceId)}/mrr-by-account${suffix ? `?${suffix}` : ""}`);
}

export interface ExportParams extends RangeParams {
  report: ExportReport;
  metric?: string;
  granularity?: Granularity;
}

/** Download a report as CSV text, reflecting the active filters. */
export function exportReportCsv(workspaceId: number, params: ExportParams): Promise<string> {
  const query = new URLSearchParams(rangeQuery(params));
  query.set("report", params.report);
  if (params.metric) query.set("metric", params.metric);
  if (params.granularity) query.set("granularity", params.granularity);
  return api.text(`${base(workspaceId)}/analytics/export?${query.toString()}`);
}

/** Hand a CSV string to the browser as a file download. */
export function downloadCsv(filename: string, content: string): void {
  const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
