import { useQuery } from "@tanstack/react-query";
import { Activity, MousePointerClick, Repeat, Zap } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { CohortTable } from "../../components/common/CohortTable";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  fetchEngagement,
  fetchFeatureAdoption,
  fetchFunnel,
  fetchProductRetention,
} from "../../services/product";
import { formatMetricValue } from "../overview/KeyMetrics";

const pct = (value: number | null) => (value === null ? "—" : formatMetricValue(value, "ratio"));

/** Product Intelligence: engagement, funnels, adoption and retention. */
export function ProductIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id;
  const rangeParams = { from, to };

  const engagement = useQuery({
    queryKey: ["engagement", workspaceId, from, to],
    queryFn: () => fetchEngagement(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });
  const funnel = useQuery({
    queryKey: ["funnel", workspaceId, from, to],
    queryFn: () => fetchFunnel(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });
  const adoption = useQuery({
    queryKey: ["feature-adoption", workspaceId, from, to],
    queryFn: () => fetchFeatureAdoption(workspaceId!, rangeParams),
    // B2B-only endpoint: the backend answers 404 on B2C workspaces by design.
    enabled: !!workspaceId && current?.business_model === "b2b",
    retry: 1,
  });
  const retention = useQuery({
    queryKey: ["product-retention", workspaceId, from, to],
    queryFn: () => fetchProductRetention(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });

  if (engagement.isLoading || funnel.isLoading || retention.isLoading) {
    return <LoadingState />;
  }
  if (engagement.isError) {
    return <ErrorState message={(engagement.error as Error).message} />;
  }
  const engagementData = engagement.data;
  const funnelData = funnel.data;
  const retentionData = retention.data;
  if (!engagementData || !funnelData || !retentionData) return null;

  const stats = [
    {
      label: "Active users",
      value: engagementData.active_subjects,
      sub: `of ${engagementData.total_subjects}`,
      icon: Zap,
    },
    {
      label: "Engagement",
      value: pct(engagementData.engagement_rate),
      sub: "active ÷ total",
      icon: Activity,
    },
    { label: "Stickiness", value: pct(engagementData.stickiness), sub: "DAU ÷ MAU", icon: Repeat },
    {
      label: "Activation",
      value: pct(engagementData.activation_rate),
      sub: `${engagementData.activated_subjects} of ${engagementData.signup_subjects} signups`,
      icon: MousePointerClick,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Product Intelligence"
        description="Engagement, activation, funnels and feature adoption computed from the internal event stream."
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => (
          <StatCard key={stat.label} {...stat} />
        ))}
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <h2 className="text-sm font-semibold text-gray-900">
            Conversion funnel
            <span className="ml-2 font-normal text-gray-500">
              {funnelData.steps.map((step) => step.key).join(" → ")}
            </span>
          </h2>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={funnelData.steps} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="key" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip
                  formatter={(value, _name, item) => [
                    `${value} users (${pct(item.payload.conversion ?? null)} from previous step)`,
                    "Users",
                  ]}
                />
                <Bar dataKey="subjects" fill="#4f46e5" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="mt-4 w-full text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                <th className="py-1 font-medium">Step</th>
                <th className="py-1 text-right font-medium">Users</th>
                <th className="py-1 text-right font-medium">From previous</th>
                <th className="py-1 text-right font-medium">Overall</th>
              </tr>
            </thead>
            <tbody>
              {funnelData.steps.map((step) => (
                <tr key={step.key} className="border-t border-gray-50">
                  <td className="py-1.5 text-gray-700">{step.key}</td>
                  <td className="py-1.5 text-right tabular-nums">{step.subjects}</td>
                  <td className="py-1.5 text-right tabular-nums">{pct(step.conversion)}</td>
                  <td className="py-1.5 text-right tabular-nums">{pct(step.overall)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-900">Sessions</h2>
          <dl className="mt-4 space-y-3 text-sm">
            <Metric label="Sessions in range" value={retentionData.sessions.sessions} />
            <Metric label="Events per session" value={retentionData.sessions.events_per_session} />
            <Metric label="Sessions per user" value={retentionData.sessions.sessions_per_subject} />
            <Metric label="DAU (avg)" value={engagementData.avg_dau} />
            <Metric label="DAU (peak)" value={engagementData.peak_dau} />
            <Metric label="WAU / MAU" value={`${engagementData.wau} / ${engagementData.mau}`} />
          </dl>
        </section>
      </div>

      {adoption.data && (
        <section className="mt-6 rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-gray-900">
            Feature adoption
            <span className="ml-2 font-normal text-gray-500">
              {adoption.data.total_accounts} accounts in range
            </span>
          </h2>
          {adoption.data.features.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">No features registered yet.</p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="py-1 font-medium">Feature</th>
                    <th className="py-1 text-right font-medium">Accounts</th>
                    <th className="py-1 text-right font-medium">Uses</th>
                    <th className="py-1 text-right font-medium">Adoption</th>
                  </tr>
                </thead>
                <tbody>
                  {adoption.data.features.map((feature) => (
                    <tr key={feature.key} className="border-t border-gray-50">
                      <td className="py-1.5 text-gray-700">{feature.name}</td>
                      <td className="py-1.5 text-right tabular-nums">{feature.accounts}</td>
                      <td className="py-1.5 text-right tabular-nums">{feature.usage}</td>
                      <td className="py-1.5 text-right tabular-nums">
                        {pct(feature.adoption_rate)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <section className="mt-6 rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-gray-900">
          Weekly retention
          <span className="ml-2 font-normal text-gray-500">cohorted by first event</span>
        </h2>
        {retentionData.retention.length === 0 ? (
          <p className="mt-3 text-sm text-gray-500">No events in this range.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <CohortTable rows={retentionData.retention} />
          </div>
        )}
      </section>
    </div>
  );
}

function StatCard({
  label,
  value,
  sub,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  sub: string;
  icon: typeof Zap;
}) {
  return (
    <div className="rounded-lg border border-gray-100 bg-white p-4 shadow-sm">
      <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-gray-400">
        <Icon className="h-3.5 w-3.5" aria-hidden />
        {label}
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums text-gray-900">{value}</div>
      <div className="mt-1 text-xs text-gray-500">{sub}</div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number | null }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-gray-500">{label}</dt>
      <dd className="font-medium tabular-nums text-gray-900">{value === null ? "—" : value}</dd>
    </div>
  );
}
