import { Activity, AlertTriangle, Loader2 } from "lucide-react";
import { useHealth } from "../../hooks/useHealth";

/**
 * Live backend status pill (top bar).
 * Shows real data from /api/v1/health - never a hardcoded "connected".
 */
export function StatusIndicator() {
  const { data, isPending, isError, refetch, isFetching } = useHealth();

  if (isPending) {
    return (
      <span className="flex items-center gap-1.5 text-xs text-gray-500">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        Connecting…
      </span>
    );
  }

  if (isError) {
    return (
      <button
        type="button"
        onClick={() => refetch()}
        className="flex items-center gap-1.5 rounded border border-danger-600/30 bg-danger-50 px-2 py-1 text-xs font-medium text-danger-600 hover:bg-danger-50/70"
        title="Backend unreachable - click to retry"
      >
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
        API offline
      </button>
    );
  }

  return (
    <span
      className="flex items-center gap-1.5 rounded border border-success-600/25 bg-success-50 px-2 py-1 text-xs font-medium text-success-600"
      title={`${data?.service} ${data?.version} (${data?.environment})`}
      data-testid="status-online"
    >
      <Activity className={`h-3.5 w-3.5 ${isFetching ? "animate-pulse" : ""}`} aria-hidden="true" />
      API online
    </span>
  );
}
