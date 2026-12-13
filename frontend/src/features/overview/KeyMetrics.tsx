import { useQuery } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { ErrorState, LoadingState } from "../../components/common/states";
import { useCurrency } from "../../hooks/useCurrency";
import { fetchScorecard } from "../../services/analytics";
import type { MetricUnit, ScorecardItem } from "../../types/analytics";

/**
 * Format a metric value honestly by unit: null is an em dash, never a 0.
 * Currency values are prefixed with the workspace's ISO currency once the
 * profile has loaded; until then they render as plain grouped numbers.
 */
export function formatMetricValue(
  value: number | null,
  unit: MetricUnit,
  currency?: string | null,
): string {
  if (value === null) return "—";
  if (unit === "ratio") return `${(value * 100).toFixed(1)}%`;
  const options: Intl.NumberFormatOptions = {
    maximumFractionDigits: unit === "count" ? 0 : 2,
  };
  if (unit === "currency" && currency) {
    try {
      return new Intl.NumberFormat(undefined, {
        ...options,
        style: "currency",
        currency,
      }).format(value);
    } catch {
      return `${currency} ${new Intl.NumberFormat(undefined, options).format(value)}`;
    }
  }
  return new Intl.NumberFormat(undefined, options).format(value);
}

/** Delta versus the previous equal-length period; direction is not judged. */
function ChangeBadge({ item, currency }: { item: ScorecardItem; currency: string | null }) {
  if (item.value === null || item.change === null) {
    return <span className="text-xs text-gray-400">no comparison</span>;
  }
  if (item.change === 0) {
    return <span className="text-xs text-gray-400">no change</span>;
  }
  const up = item.change > 0;
  const text =
    item.change_pct !== null
      ? `${up ? "+" : "−"}${Math.abs(item.change_pct * 100).toFixed(1)}%`
      : `${up ? "+" : "−"}${formatMetricValue(Math.abs(item.change), item.unit, currency)}`;
  return (
    <span className="text-xs font-medium text-gray-500">
      <span aria-hidden="true">{up ? "▲" : "▼"}</span> {text}
      <span className="font-normal text-gray-400"> vs previous period</span>
    </span>
  );
}

/**
 * The Overview KPI strip: the workspace's default scorecard (chosen by the
 * backend from its business model) over the global date range.
 */
export function KeyMetrics() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const currency = useCurrency();

  const scorecard = useQuery({
    queryKey: ["scorecard", current?.id, from, to],
    queryFn: () => {
      if (!current) throw new Error("No workspace selected");
      return fetchScorecard(current.id, { from, to });
    },
    enabled: current !== null,
    retry: 1,
  });

  if (!current) return null;

  return (
    <section aria-label="Key metrics" className="mt-6">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
          <KeyRound className="h-4 w-4 text-gray-400" aria-hidden="true" />
          Key metrics
        </h2>
        <span className="text-xs tabular-nums text-gray-400">
          {from} – {to} · vs previous period
        </span>
      </div>

      <div className="mt-3">
        {scorecard.isPending ? (
          <LoadingState label="Loading metrics…" />
        ) : scorecard.isError ? (
          <ErrorState message={scorecard.error.message} onRetry={() => void scorecard.refetch()} />
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {scorecard.data?.items.map((item) => (
              <li
                key={item.key}
                className="rounded border border-gray-200 bg-white p-4"
                title={item.key}
              >
                <p className="text-xs font-medium uppercase tracking-wide text-gray-400">
                  {item.label}
                </p>
                <p className="mt-2 text-2xl font-semibold tabular-nums text-gray-900">
                  {formatMetricValue(item.value, item.unit, currency)}
                </p>
                <p className="mt-1.5">
                  <ChangeBadge item={item} currency={currency} />
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
