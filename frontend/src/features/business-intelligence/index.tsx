import { useQuery } from "@tanstack/react-query";
import { Download, Layers, TrendingUp } from "lucide-react";
import { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  downloadCsv,
  exportReportCsv,
  fetchMrrByAccount,
  fetchMetricSeries,
  fetchPnl,
  fetchRevenueByProduct,
} from "../../services/analytics";
import type { PnlRow, RankedItem } from "../../types/analytics";
import { KeyMetrics, formatMetricValue } from "../overview/KeyMetrics";
import { useCurrency } from "../../hooks/useCurrency";

/**
 * Business Intelligence: the P&L (B2C) or MRR waterfall (B2B), a trend
 * chart, dimension performance and contribution tables — every number comes
 * from the shared analytics engine over the global date range, and the CSV
 * export reflects exactly those filters.
 */
export function BusinessIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const currency = useCurrency();
  const [exportError, setExportError] = useState<string | null>(null);

  const workspaceId = current?.id ?? null;
  const isB2c = current?.business_model === "b2c";
  const trendMetric = isB2c ? "revenue" : "mrr";
  const breakdownDim = isB2c ? "channel" : "segment";
  const enabled = workspaceId !== null;

  const trend = useQuery({
    queryKey: ["bi", "trend", workspaceId, from, to],
    queryFn: () => fetchMetricSeries(workspaceId!, trendMetric, { from, to }),
    enabled,
    retry: 1,
  });
  const pnl = useQuery({
    queryKey: ["bi", "pnl", workspaceId, from, to],
    queryFn: () => fetchPnl(workspaceId!, { from, to }),
    enabled,
    retry: 1,
  });
  const breakdown = useQuery({
    queryKey: ["bi", "breakdown", workspaceId, from, to],
    queryFn: () =>
      fetchMetricSeries(workspaceId!, trendMetric, { from, to, breakdown: breakdownDim }),
    enabled,
    retry: 1,
  });
  const ranked = useQuery({
    queryKey: ["bi", "ranked", workspaceId, from, to, String(isB2c)],
    queryFn: () =>
      isB2c
        ? fetchRevenueByProduct(workspaceId!, { from, to, limit: 10 })
        : fetchMrrByAccount(workspaceId!, { from, to, limit: 10 }),
    enabled,
    retry: 1,
  });

  async function exportCsv(report: "pnl" | "series") {
    if (workspaceId === null) return;
    try {
      setExportError(null);
      const content = await exportReportCsv(
        workspaceId,
        report === "series"
          ? { report, metric: trendMetric, granularity: "day", from, to }
          : { report, from, to },
      );
      downloadCsv(`duo-${report}-${from}_${to}.csv`, content);
    } catch (error) {
      setExportError(error instanceof Error ? error.message : "Export failed");
    }
  }

  const trendData = (trend.data?.points ?? []).map((point) => ({
    period: point.period,
    value: point.value ?? 0,
  }));
  const breakdownData = (breakdown.data?.breakdown ?? []).map((item) => ({
    key: item.key,
    value: item.value ?? 0,
  }));

  return (
    <div>
      <PageHeader
        title="Business Intelligence"
        description={
          isB2c
            ? "Profit & loss, revenue trend, channel performance and product contribution — calculated from stored transaction data."
            : "MRR waterfall, recurring-revenue trend, segment performance and account concentration — calculated from subscription data."
        }
        actions={
          <>
            <button
              type="button"
              onClick={() => void exportCsv("pnl")}
              disabled={!enabled}
              className="flex items-center gap-1.5 rounded border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export {isB2c ? "P&L" : "MRR waterfall"} CSV
            </button>
            <button
              type="button"
              onClick={() => void exportCsv("series")}
              disabled={!enabled}
              className="flex items-center gap-1.5 rounded border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Export trend CSV
            </button>
          </>
        }
      />

      {exportError ? (
        <div className="mt-4">
          <ErrorState message={exportError} onRetry={() => setExportError(null)} />
        </div>
      ) : null}

      <KeyMetrics />

      {/* ------------------------------------------------------------ trend */}
      <section aria-label="Revenue trend" className="mt-8">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
          <TrendingUp className="h-4 w-4 text-gray-400" aria-hidden="true" />
          {isB2c ? "Revenue trend" : "MRR trend"}
          {trend.data ? (
            <span className="ml-2 font-normal text-gray-400">
              total {formatMetricValue(trend.data.total, trend.data.metric.unit, currency)} ·{" "}
              {trend.data.range.from} – {trend.data.range.to}
            </span>
          ) : null}
        </h2>
        <div className="mt-3 rounded border border-gray-200 bg-white p-4">
          {trend.isPending ? (
            <LoadingState label="Loading trend…" />
          ) : trend.isError ? (
            <ErrorState message={trend.error.message} onRetry={() => void trend.refetch()} />
          ) : (
            <div className="h-56 w-full" data-testid="trend-chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trendData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                  <defs>
                    <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#4f46e5" stopOpacity={0.25} />
                      <stop offset="100%" stopColor="#4f46e5" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="period" tick={{ fontSize: 10 }} minTickGap={28} />
                  <YAxis tick={{ fontSize: 10 }} width={56} />
                  <Tooltip />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke="#4f46e5"
                    fill="url(#trendFill)"
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>

      {/* -------------------------------------------------- P&L / waterfall */}
      <section aria-label="Profit and loss" className="mt-8">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
          <Layers className="h-4 w-4 text-gray-400" aria-hidden="true" />
          {isB2c ? "Profit & loss" : "MRR waterfall"}
          <span className="font-normal text-gray-400">vs previous period</span>
        </h2>
        <div className="mt-3">
          {pnl.isPending ? (
            <LoadingState label="Loading statement…" />
          ) : pnl.isError ? (
            <ErrorState message={pnl.error.message} onRetry={() => void pnl.refetch()} />
          ) : (
            <div className="overflow-x-auto rounded border border-gray-200 bg-white">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-4 py-2.5 font-medium">Line</th>
                    <th className="px-4 py-2.5 text-right font-medium">Value</th>
                    <th className="px-4 py-2.5 text-right font-medium">Previous</th>
                    <th className="px-4 py-2.5 text-right font-medium">Change</th>
                  </tr>
                </thead>
                <tbody>
                  {pnl.data?.rows.map((row) => (
                    <tr key={row.key} className="border-b border-gray-50 last:border-0">
                      <td className="px-4 py-2.5 text-gray-700">{row.label}</td>
                      <td className="px-4 py-2.5 text-right font-medium tabular-nums text-gray-900">
                        {formatMetricValue(row.value, row.unit, currency)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-gray-500">
                        {formatMetricValue(row.previous, row.unit, currency)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-gray-500">
                        {changeText(row, currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {/* --------------------------------------------------- dimension perf */}
      <section aria-label="Dimension performance" className="mt-8">
        <h2 className="text-sm font-semibold text-gray-700">
          {isB2c ? "Revenue by channel" : "MRR by segment"}
        </h2>
        <div className="mt-3 rounded border border-gray-200 bg-white p-4">
          {breakdown.isPending ? (
            <LoadingState label="Loading breakdown…" />
          ) : breakdown.isError ? (
            <ErrorState
              message={breakdown.error.message}
              onRetry={() => void breakdown.refetch()}
            />
          ) : breakdownData.length === 0 ? (
            <p className="py-6 text-center text-sm text-gray-500">
              No {isB2c ? "orders" : "subscriptions"} in this range.
            </p>
          ) : (
            <div className="h-52 w-full" data-testid="breakdown-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={breakdownData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="key" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 10 }} width={56} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#4f46e5" isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>

      {/* ------------------------------------------------------- contribution */}
      <section aria-label="Contribution" className="mt-8">
        <h2 className="text-sm font-semibold text-gray-700">
          {isB2c ? "Top products by revenue" : "MRR concentration by account"}
        </h2>
        <div className="mt-3">
          {ranked.isPending ? (
            <LoadingState label="Loading contribution…" />
          ) : ranked.isError ? (
            <ErrorState message={ranked.error.message} onRetry={() => void ranked.refetch()} />
          ) : ranked.data && ranked.data.items.length > 0 ? (
            <div className="overflow-x-auto rounded border border-gray-200 bg-white">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="px-4 py-2.5 font-medium">{isB2c ? "Product" : "Account"}</th>
                    <th className="px-4 py-2.5 text-right font-medium">
                      {isB2c ? "Revenue" : "MRR"}
                    </th>
                    <th className="px-4 py-2.5 text-right font-medium">Share</th>
                  </tr>
                </thead>
                <tbody>
                  {ranked.data.items.map((item: RankedItem) => (
                    <tr key={item.key} className="border-b border-gray-50 last:border-0">
                      <td className="px-4 py-2.5 text-gray-700">{item.label}</td>
                      <td className="px-4 py-2.5 text-right font-medium tabular-nums text-gray-900">
                        {formatMetricValue(item.value, "currency", currency)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-gray-500">
                        {(item.share * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="rounded border border-gray-200 bg-white px-4 py-6 text-center text-sm text-gray-500">
              Nothing contributed in this range yet.
            </p>
          )}
        </div>
      </section>
    </div>
  );
}

/** Delta cell: percentage when defined, absolute change otherwise. */
function changeText(row: PnlRow, currency?: string | null): string {
  if (row.value === null || row.change === null) return "—";
  if (row.change === 0) return "0";
  if (row.change_pct !== null) {
    return `${row.change_pct > 0 ? "+" : "−"}${Math.abs(row.change_pct * 100).toFixed(1)}%`;
  }
  return `${row.change > 0 ? "+" : "−"}${formatMetricValue(Math.abs(row.change), row.unit, currency)}`;
}
