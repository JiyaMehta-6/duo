import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, BrainCircuit, PlayCircle, ShieldAlert, TrendingUp } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart as ReLineChart,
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
  fetchAnomalies,
  fetchChurnRisk,
  fetchForecast,
  fetchModels,
  trainModel,
} from "../../services/predictive";
import type { Model, ModelList } from "../../types/predictive";

const RISK_STYLES: Record<string, string> = {
  high: "bg-rose-50 text-rose-700",
  medium: "bg-amber-50 text-amber-700",
  low: "bg-emerald-50 text-emerald-700",
};

/** Grouped, at most two decimals — money-like values without raw float noise. */
function fmt(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
}

/** Model error metrics: grouped, two decimals — never raw float noise. */
function formatError(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

/** Predictive Intelligence: forecast, anomalies, churn risk, model registry. */
export function PredictiveIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id;
  const rangeParams = { from, to };
  const queryClient = useQueryClient();

  const forecast = useQuery({
    queryKey: ["forecast", workspaceId, from, to],
    queryFn: () => fetchForecast(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });
  const anomalies = useQuery({
    queryKey: ["anomalies", workspaceId, from, to],
    queryFn: () => fetchAnomalies(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });
  const churn = useQuery({
    queryKey: ["churn-risk", workspaceId, from, to],
    queryFn: () => fetchChurnRisk(workspaceId!, rangeParams),
    enabled: !!workspaceId,
    retry: 1,
  });
  const models = useQuery({
    queryKey: ["models", workspaceId],
    queryFn: () => fetchModels(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });

  const train = useMutation({
    mutationFn: (modelKey: string) => trainModel(workspaceId!, modelKey, { from, to }),
    // The train response carries the updated model, so the cache is written
    // from it directly instead of waiting for a refetch.
    onSuccess: (detail) => {
      queryClient.setQueryData<ModelList>(
        ["models", workspaceId],
        (old) =>
          old && {
            models: old.models.map((model) =>
              model.model_key === detail.model.model_key ? detail.model : model,
            ),
          },
      );
    },
  });

  if (forecast.isLoading || anomalies.isLoading || churn.isLoading || models.isLoading) {
    return <LoadingState />;
  }
  if (forecast.isError) {
    return <ErrorState message={(forecast.error as Error).message} />;
  }
  const forecastData = forecast.data;
  const anomalyData = anomalies.data;
  const churnData = churn.data;
  const modelData = models.data;
  if (!forecastData || !anomalyData || !churnData || !modelData) return null;

  const chartData = [
    ...forecastData.history.map((point) => ({
      period: point.period,
      history: point.value,
      forecast: null as number | null,
      lower: null as number | null,
      upper: null as number | null,
    })),
    ...forecastData.forecast.map((point) => ({
      period: point.period,
      history: null as number | null,
      forecast: point.value,
      lower: point.lower,
      upper: point.upper,
    })),
  ];
  const flagged = anomalyData.points.filter((point) => point.flagged);
  const fitMae = forecastData.fit.mae;
  const fitRmse = forecastData.fit.rmse;

  return (
    <div>
      <PageHeader
        title="Predictive Intelligence"
        description="Local forecasting with time-aware validation, anomaly detection, churn risk and a versioned model registry — every number reports its own limits."
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Forecast */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <TrendingUp className="h-4 w-4 text-indigo-600" aria-hidden />
              {forecastData.metric.label} forecast
              <span className="font-normal text-gray-400">
                {forecastData.granularity} · {forecastData.horizon} periods ahead
              </span>
            </h2>
            <span className="rounded bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
              holdout MAE {formatError(fitMae)}
            </span>
          </div>

          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <ReLineChart data={chartData} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="period" tick={{ fontSize: 10 }} stroke="#94a3b8" />
                <YAxis tick={{ fontSize: 10 }} stroke="#94a3b8" width={44} />
                <Tooltip
                  formatter={(value, name) =>
                    value === null || value === undefined
                      ? ["—", String(name)]
                      : [Number(value).toFixed(2), String(name)]
                  }
                />
                <Line
                  type="monotone"
                  dataKey="history"
                  stroke="#6366f1"
                  strokeWidth={2}
                  dot={false}
                  name="actual"
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="forecast"
                  stroke="#6366f1"
                  strokeWidth={2}
                  strokeDasharray="5 4"
                  dot={{ r: 2 }}
                  name="forecast"
                  connectNulls={false}
                />
              </ReLineChart>
            </ResponsiveContainer>
          </div>

          <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <Metric label="Train periods" value={String(forecastData.train_rows)} />
            <Metric label="Holdout periods" value={String(forecastData.test_rows)} />
            <Metric label="MAE" value={formatError(fitMae)} />
            <Metric label="RMSE" value={formatError(fitRmse)} />
          </dl>
          <p
            className="mt-3 flex items-start gap-1.5 text-xs text-gray-500"
            data-testid="forecast-limit"
          >
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden />
            {String(forecastData.limitations.note ?? "")}
          </p>
        </section>

        {/* Anomalies */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <ShieldAlert className="h-4 w-4 text-rose-600" aria-hidden />
            Anomalies
            <span className="font-normal text-gray-400">z &gt; {anomalyData.threshold}</span>
          </h2>
          <div className="mt-3 grid grid-cols-3 gap-2 text-center">
            <Stat label="Flagged" value={anomalyData.anomalies} testId="anomaly-count" />
            <Stat label="Median" value={anomalyData.median} testId="anomaly-median" />
            <Stat label="MAD" value={anomalyData.mad} testId="anomaly-mad" />
          </div>
          {flagged.length === 0 ? (
            <p className="mt-4 text-sm text-gray-500">
              No period deviates beyond {anomalyData.threshold} modified z-scores.
            </p>
          ) : (
            <ul className="mt-4 space-y-2" data-testid="anomaly-list">
              {flagged.map((point) => (
                <li
                  key={point.period}
                  className="flex items-center justify-between rounded-md bg-rose-50 px-3 py-2 text-sm"
                >
                  <span className="font-medium text-rose-800">{point.period}</span>
                  <span className="tabular-nums text-rose-700">
                    {fmt(point.value)} · z {point.z === null ? "—" : point.z.toFixed(2)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-gray-500">
            Iglewicz–Hoaglin modified z-score against the range median — descriptive, not causal.
          </p>
        </section>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Churn risk */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <BrainCircuit className="h-4 w-4 text-violet-600" aria-hidden />
            Customer churn risk
            <span className="font-normal text-gray-400">
              {churnData.customers_scored} scored · {churnData.high} high · {churnData.medium}{" "}
              medium · {churnData.low} low
            </span>
          </h2>
          {churnData.customers.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500">No paid orders in this range.</p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-sm" data-testid="churn-table">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400">
                    <th className="py-1 font-medium">Customer</th>
                    <th className="py-1 text-right font-medium">Risk</th>
                    <th className="py-1 text-right font-medium">Recency</th>
                    <th className="py-1 text-right font-medium">Frequency</th>
                    <th className="py-1 text-right font-medium">Cadence</th>
                    <th className="py-1 text-right font-medium">Orders</th>
                    <th className="py-1 text-right font-medium">Value</th>
                    <th className="py-1 text-right font-medium">CLV est.</th>
                  </tr>
                </thead>
                <tbody>
                  {churnData.customers.map((customer) => (
                    <tr key={customer.customer_id} className="border-t border-gray-50">
                      <td className="py-1.5 text-gray-700">{customer.email}</td>
                      <td className="py-1.5 text-right">
                        <span
                          className={`rounded px-1.5 py-0.5 text-xs font-medium ${RISK_STYLES[customer.label]}`}
                          data-testid={`risk-${customer.label}`}
                        >
                          {(customer.risk * 100).toFixed(0)}% {customer.label}
                        </span>
                      </td>
                      <td className="py-1.5 text-right tabular-nums">
                        {(customer.components.recency * 100).toFixed(0)}%
                      </td>
                      <td className="py-1.5 text-right tabular-nums">
                        {(customer.components.frequency * 100).toFixed(0)}%
                      </td>
                      <td className="py-1.5 text-right tabular-nums">
                        {(customer.components.cadence * 100).toFixed(0)}%
                      </td>
                      <td className="py-1.5 text-right tabular-nums">{customer.orders}</td>
                      <td className="py-1.5 text-right tabular-nums">{fmt(customer.value)}</td>
                      <td className="py-1.5 text-right font-medium tabular-nums">
                        {fmt(customer.clv_estimate)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-xs text-gray-500">{churnData.note}</p>
        </section>

        {/* Model registry */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <PlayCircle className="h-4 w-4 text-emerald-600" aria-hidden />
            Model registry
          </h2>
          {modelData.models.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500" data-testid="registry-empty">
              No models trained yet — train one to record a versioned run.
            </p>
          ) : (
            <ul className="mt-4 space-y-3">
              {modelData.models.map((model) => (
                <ModelCard
                  key={model.model_key}
                  model={model}
                  training={train.isPending && train.variables === model.model_key}
                />
              ))}
            </ul>
          )}
          <div className="mt-4 space-y-2">
            {(["revenue_forecast", "metric_anomaly", "customer_churn"] as const).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => train.mutate(key)}
                disabled={train.isPending}
                className="w-full rounded-md border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
              >
                Train {key.replace(/_/g, " ")}
              </button>
            ))}
          </div>
          {train.isError && (
            <p className="mt-3 flex items-start gap-1.5 text-sm text-rose-600" role="alert">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              {(train.error as Error).message}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

function ModelCard({ model, training }: { model: Model; training: boolean }) {
  const latest = model.runs[0];
  return (
    <li
      className="rounded-md border border-gray-50 bg-gray-50/50 p-3"
      data-testid={`model-${model.model_key}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium text-gray-800">{model.display_name}</span>
        <span className="text-xs text-gray-400">
          {training ? "training…" : `${model.runs.length} run${model.runs.length === 1 ? "" : "s"}`}
        </span>
      </div>
      <p className="mt-0.5 text-xs text-gray-500">{model.algorithm}</p>
      {latest && (
        <>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {Object.entries(latest.metrics).map(([key, value]) => (
              <span
                key={key}
                className="rounded bg-white px-1.5 py-0.5 text-[10px] text-gray-600"
                data-testid={`metric-${model.model_key}-${key}`}
              >
                {key} {value}
              </span>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-gray-500">
            v{latest.version} · {latest.validation_strategy}
          </p>
        </>
      )}
    </li>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-gray-50 p-2.5">
      <dt className="text-[11px] font-medium uppercase tracking-wide text-gray-400">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums text-gray-900">{value}</dd>
    </div>
  );
}

function Stat({ label, value, testId }: { label: string; value: number; testId: string }) {
  const display = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value);
  return (
    <div className="rounded-lg bg-gray-50 p-2.5" data-testid={testId}>
      <div className="text-[11px] font-medium uppercase tracking-wide text-gray-400">{label}</div>
      <div className="mt-0.5 text-lg font-semibold tabular-nums text-gray-900">{display}</div>
    </div>
  );
}
