import { useQuery } from "@tanstack/react-query";
import { HeartPulse, Layers, Users } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  fetchAccountHealth,
  fetchCohorts,
  fetchCustomerValue,
  fetchRfm,
} from "../../services/customers";
import type { AccountHealth, CohortRow, RfmCustomer } from "../../types/customers";
import { formatMetricValue } from "../overview/KeyMetrics";

/**
 * Customer Intelligence: RFM segments, historical customer value (with an
 * honest CAC gap), cohort retention heatmaps for B2C — and subscription
 * account health for B2B. Every number comes from the endpoints over the
 * global date range; nothing here is predicted (Phase 8 does that).
 */
export function CustomerIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id ?? null;
  const isB2c = current?.business_model === "b2c";
  const enabled = workspaceId !== null;

  const value = useQuery({
    queryKey: ["ci", "value", workspaceId, from, to],
    queryFn: () => fetchCustomerValue(workspaceId!, { from, to }),
    enabled: enabled && isB2c,
    retry: 1,
  });
  const rfm = useQuery({
    queryKey: ["ci", "rfm", workspaceId, from, to],
    queryFn: () => fetchRfm(workspaceId!, { from, to, limit: 25 }),
    enabled: enabled && isB2c,
    retry: 1,
  });
  const cohorts = useQuery({
    queryKey: ["ci", "cohorts", workspaceId, from, to],
    queryFn: () => fetchCohorts(workspaceId!, { from, to }),
    enabled: enabled && isB2c,
    retry: 1,
  });
  const health = useQuery({
    queryKey: ["ci", "health", workspaceId, from, to],
    queryFn: () => fetchAccountHealth(workspaceId!, { from, to }),
    enabled: enabled && !isB2c,
    retry: 1,
  });

  return (
    <div>
      <PageHeader
        title="Customer Intelligence"
        description={
          isB2c
            ? "RFM segmentation, historical customer value and cohort retention — computed from stored orders."
            : "Account health, renewals and MRR concentration — computed from subscription data."
        }
      />

      {isB2c ? (
        <>
          <section aria-label="Customer value" className="mt-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
              <Users className="h-4 w-4 text-gray-400" aria-hidden="true" />
              Customer value
              <span className="font-normal text-gray-400">in range</span>
            </h2>
            <div className="mt-3">
              {value.isPending ? (
                <LoadingState label="Loading value…" />
              ) : value.isError ? (
                <ErrorState message={value.error.message} onRetry={() => void value.refetch()} />
              ) : (
                <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
                  <Stat label="Paying customers" value={String(value.data.paying_customers)} />
                  <Stat
                    label="Revenue / customer"
                    value={formatMetricValue(value.data.revenue_per_customer, "currency")}
                    hint="historical CLV"
                  />
                  <Stat
                    label="Repeat rate"
                    value={formatMetricValue(value.data.repeat_rate, "ratio")}
                  />
                  <Stat
                    label="Orders / customer"
                    value={
                      value.data.avg_orders_per_customer === null
                        ? "—"
                        : value.data.avg_orders_per_customer.toFixed(2)
                    }
                  />
                  <Stat
                    label="Avg lifespan"
                    value={
                      value.data.avg_lifespan_days === null
                        ? "—"
                        : `${value.data.avg_lifespan_days.toFixed(1)} d`
                    }
                  />
                  <Stat label="CAC" value="Not tracked" hint={value.data.note} />
                </div>
              )}
            </div>
          </section>

          <section aria-label="RFM segmentation" className="mt-8">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
              <Layers className="h-4 w-4 text-gray-400" aria-hidden="true" />
              RFM segments
              {rfm.data ? (
                <span className="ml-2 font-normal text-gray-400">
                  {rfm.data.total_buyers} buyer{rfm.data.total_buyers === 1 ? "" : "s"} ·{" "}
                  {rfm.data.range.from} – {rfm.data.range.to}
                </span>
              ) : null}
            </h2>
            <div className="mt-3 grid gap-4 lg:grid-cols-2">
              <div className="rounded border border-gray-200 bg-white p-4">
                {rfm.isPending ? (
                  <LoadingState label="Loading segments…" />
                ) : rfm.isError ? (
                  <ErrorState message={rfm.error.message} onRetry={() => void rfm.refetch()} />
                ) : rfm.data.segments.length === 0 ? (
                  <p className="py-10 text-center text-sm text-gray-500">
                    No paid orders in this range.
                  </p>
                ) : (
                  <div className="h-52 w-full" data-testid="rfm-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={rfm.data.segments}
                        margin={{ top: 8, right: 12, bottom: 0, left: 0 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                        <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 10 }} width={40} />
                        <Tooltip />
                        <Bar dataKey="customers" fill="#4f46e5" isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
              <div className="rounded border border-gray-200 bg-white p-4">
                {rfm.isPending ? (
                  <LoadingState label="Loading buyers…" />
                ) : rfm.isError ? (
                  <ErrorState message={rfm.error.message} onRetry={() => void rfm.refetch()} />
                ) : rfm.data.customers.length === 0 ? (
                  <p className="py-10 text-center text-sm text-gray-500">No buyers to score yet.</p>
                ) : (
                  <div className="max-h-52 overflow-y-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                          <th className="px-2 py-2 font-medium">Buyer</th>
                          <th className="px-2 py-2 text-right font-medium">Rec.</th>
                          <th className="px-2 py-2 text-right font-medium">Freq</th>
                          <th className="px-2 py-2 text-right font-medium">Monetary</th>
                          <th className="px-2 py-2 font-medium">RFM</th>
                          <th className="px-2 py-2 font-medium">Segment</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rfm.data.customers.map((buyer: RfmCustomer) => (
                          <tr key={buyer.id} className="border-b border-gray-50 last:border-0">
                            <td className="max-w-36 truncate px-2 py-1.5 text-gray-700">
                              {buyer.label}
                            </td>
                            <td className="px-2 py-1.5 text-right tabular-nums text-gray-500">
                              {buyer.recency_days}d
                            </td>
                            <td className="px-2 py-1.5 text-right tabular-nums text-gray-500">
                              {buyer.frequency}
                            </td>
                            <td className="px-2 py-1.5 text-right tabular-nums text-gray-900">
                              {formatMetricValue(buyer.monetary, "currency")}
                            </td>
                            <td className="px-2 py-1.5 tabular-nums text-gray-500">
                              {buyer.r}
                              {buyer.f}
                              {buyer.m}
                            </td>
                            <td className="px-2 py-1.5">
                              <SegmentBadge segment={buyer.segment} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </section>

          <section aria-label="Cohort retention" className="mt-8">
            <h2 className="text-sm font-semibold text-gray-700">Cohort retention</h2>
            <div className="mt-3 rounded border border-gray-200 bg-white p-4">
              {cohorts.isPending ? (
                <LoadingState label="Loading cohorts…" />
              ) : cohorts.isError ? (
                <ErrorState
                  message={cohorts.error.message}
                  onRetry={() => void cohorts.refetch()}
                />
              ) : cohorts.data.cohorts.length === 0 ? (
                <p className="py-8 text-center text-sm text-gray-500">
                  No customers made their first purchase in this range.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <CohortTable rows={cohorts.data.cohorts} />
                </div>
              )}
            </div>
          </section>
        </>
      ) : (
        <section aria-label="Account health" className="mt-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
            <HeartPulse className="h-4 w-4 text-gray-400" aria-hidden="true" />
            Account health
            {health.data ? (
              <span className="ml-2 font-normal text-gray-400">
                total MRR {formatMetricValue(health.data.total_mrr, "currency")} ·{" "}
                {health.data.range.from} – {health.data.range.to}
              </span>
            ) : null}
          </h2>
          <div className="mt-3">
            {health.isPending ? (
              <LoadingState label="Loading accounts…" />
            ) : health.isError ? (
              <ErrorState message={health.error.message} onRetry={() => void health.refetch()} />
            ) : health.data.accounts.length === 0 ? (
              <p className="rounded border border-gray-200 bg-white px-4 py-8 text-center text-sm text-gray-500">
                No accounts yet.
              </p>
            ) : (
              <div className="overflow-x-auto rounded border border-gray-200 bg-white">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-100 text-left text-xs uppercase tracking-wide text-gray-400">
                      <th className="px-4 py-2.5 font-medium">Account</th>
                      <th className="px-4 py-2.5 font-medium">Segment</th>
                      <th className="px-4 py-2.5 font-medium">Health</th>
                      <th className="px-4 py-2.5 text-right font-medium">MRR</th>
                      <th className="px-4 py-2.5 text-right font-medium">Seats</th>
                      <th className="px-4 py-2.5 text-right font-medium">Tenure</th>
                      <th className="px-4 py-2.5 font-medium">Renewal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {health.data.accounts.map((account: AccountHealth) => (
                      <tr key={account.id} className="border-b border-gray-50 last:border-0">
                        <td className="px-4 py-2.5 text-gray-700">{account.name}</td>
                        <td className="px-4 py-2.5 text-gray-500">{account.segment}</td>
                        <td className="px-4 py-2.5">
                          <HealthBadge health={account.health} />
                        </td>
                        <td className="px-4 py-2.5 text-right font-medium tabular-nums text-gray-900">
                          {formatMetricValue(account.mrr, "currency")}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-gray-500">
                          {account.seats}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-gray-500">
                          {account.tenure_days === null ? "—" : `${account.tenure_days} d`}
                        </td>
                        <td className="px-4 py-2.5 text-gray-500">{account.renewal_on ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded border border-gray-200 bg-white px-3 py-3" title={hint}>
      <p className="text-xs text-gray-400">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums text-gray-900">{value}</p>
      {hint ? <p className="mt-0.5 truncate text-[10px] text-gray-400">{hint}</p> : null}
    </div>
  );
}

const SEGMENT_STYLES: Record<string, string> = {
  champions: "bg-emerald-50 text-emerald-700",
  loyal: "bg-indigo-50 text-indigo-700",
  new: "bg-sky-50 text-sky-700",
  at_risk: "bg-amber-50 text-amber-700",
  hibernating: "bg-gray-100 text-gray-600",
};

function SegmentBadge({ segment }: { segment: string }) {
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-xs font-medium ${SEGMENT_STYLES[segment] ?? "bg-gray-100 text-gray-600"}`}
    >
      {segment.replace("_", " ")}
    </span>
  );
}

const HEALTH_STYLES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-700",
  trial: "bg-sky-50 text-sky-700",
  renewal_due: "bg-amber-50 text-amber-700",
  churned: "bg-red-50 text-red-700",
};

function HealthBadge({ health }: { health: string }) {
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-xs font-medium ${HEALTH_STYLES[health] ?? "bg-gray-100 text-gray-600"}`}
    >
      {health.replace("_", " ")}
    </span>
  );
}

/** Retention heatmap: one row per cohort, one column per month offset. */
function CohortTable({ rows }: { rows: CohortRow[] }) {
  const maxOffset = Math.max(...rows.map((row) => row.periods.length - 1));
  return (
    <table className="w-full text-sm" data-testid="cohort-table">
      <thead>
        <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
          <th className="px-3 py-2 font-medium">Cohort</th>
          <th className="px-3 py-2 text-right font-medium">Size</th>
          {Array.from({ length: maxOffset + 1 }, (_, offset) => (
            <th key={offset} className="px-3 py-2 text-center font-medium">
              M{offset}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.cohort} className="border-t border-gray-50">
            <td className="px-3 py-2 tabular-nums text-gray-700">{row.cohort}</td>
            <td className="px-3 py-2 text-right tabular-nums text-gray-500">{row.size}</td>
            {row.periods.map((cell) => (
              <td key={cell.offset} className="px-3 py-2 text-center">
                <span
                  className="inline-block w-16 rounded px-1 py-1 text-xs font-medium tabular-nums"
                  style={{
                    backgroundColor: `rgba(79, 70, 229, ${0.08 + cell.retention * 0.55})`,
                    color: cell.retention >= 0.5 ? "#ffffff" : "#374151",
                  }}
                  title={`${cell.active} of ${row.size} active`}
                >
                  {(cell.retention * 100).toFixed(0)}%
                </span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
