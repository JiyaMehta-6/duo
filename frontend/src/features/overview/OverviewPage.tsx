import { Database, GitCommitHorizontal, Server, Timer } from "lucide-react";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import { useDatabaseHealth, useHealth } from "../../hooks/useHealth";
import { NAV_ITEMS } from "../../app/navigation";
import { KeyMetrics } from "./KeyMetrics";

/**
 * Overview: the KPI scorecard computed by the shared analytics engine for the
 * current workspace and global date range, plus live platform status.
 */
export function OverviewPage() {
  const health = useHealth();
  const dbHealth = useDatabaseHealth();

  return (
    <div>
      <PageHeader
        title="Overview"
        description="Key metrics for this workspace over the selected date range, plus live platform status."
      />

      <KeyMetrics />

      <section aria-label="System status" className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatusCard
          icon={<Server className="h-4 w-4 text-accent-600" />}
          title="API service"
          isLoading={health.isPending}
          error={health.isError ? health.error.message : null}
          onRetry={() => void health.refetch()}
          value={health.data ? health.data.service : null}
          meta={health.data ? `v${health.data.version} · ${health.data.environment}` : null}
        />
        <StatusCard
          icon={<Database className="h-4 w-4 text-accent-600" />}
          title="Database"
          isLoading={dbHealth.isPending}
          error={dbHealth.isError ? dbHealth.error.message : null}
          onRetry={() => void dbHealth.refetch()}
          value={dbHealth.data ? dbHealth.data.database : null}
          meta={dbHealth.data ? `${dbHealth.data.latency_ms} ms query latency` : null}
        />
        <StatusCard
          icon={<Timer className="h-4 w-4 text-accent-600" />}
          title="Last health check"
          isLoading={health.isPending}
          error={health.isError ? health.error.message : null}
          onRetry={() => void health.refetch()}
          value={health.data ? new Date(health.data.timestamp).toLocaleTimeString() : null}
          meta={health.data ? "polled every 30 seconds" : null}
        />
      </section>

      <section aria-label="Roadmap" className="mt-8">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-700">
          <GitCommitHorizontal className="h-4 w-4 text-gray-400" aria-hidden="true" />
          Module delivery status
        </h2>
        <ul className="mt-3 divide-y divide-gray-100 rounded border border-gray-200 bg-white">
          {NAV_ITEMS.filter((item) => item.path !== "/").map((item) => (
            <li key={item.path} className="flex items-center justify-between px-4 py-2.5">
              <span className="text-sm text-gray-700">{item.label}</span>
              <span className="flex items-center gap-2 text-xs">
                {item.phase > 0 ? <span className="text-gray-400">phase {item.phase}</span> : null}
                <span className="rounded-full bg-success-50 px-2 py-0.5 font-medium text-success-600">
                  delivered
                </span>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function StatusCard({
  icon,
  title,
  value,
  meta,
  isLoading,
  error,
  onRetry,
}: {
  icon: React.ReactNode;
  title: string;
  value: string | null;
  meta: string | null;
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  return (
    <article className="rounded border border-gray-200 bg-white p-4">
      <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wide text-gray-400">
        {icon}
        {title}
      </div>
      <div className="mt-3">
        {isLoading ? (
          <LoadingState label="Checking…" />
        ) : error ? (
          <ErrorState message={error} onRetry={onRetry} />
        ) : (
          <>
            <p className="text-base font-semibold text-gray-900">{value}</p>
            {meta ? <p className="mt-1 text-xs text-gray-500">{meta}</p> : null}
          </>
        )}
      </div>
    </article>
  );
}
