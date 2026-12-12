import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListChecks, PlayCircle, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  fetchDecisionSummary,
  fetchRecommendations,
  recordOutcome,
  scanDecisions,
  transitionRecommendation,
} from "../../services/decisions";
import type { OutcomeInput, Recommendation, RecommendationStatus } from "../../types/decisions";

const STATUS_STYLES: Record<string, string> = {
  detected: "bg-amber-50 text-amber-700",
  reviewed: "bg-sky-50 text-sky-700",
  accepted: "bg-indigo-50 text-indigo-700",
  rejected: "bg-gray-100 text-gray-500",
  implemented: "bg-violet-50 text-violet-700",
  outcome_measured: "bg-emerald-50 text-emerald-700",
};

const PRIORITY_STYLES: Record<string, string> = {
  low: "bg-gray-100 text-gray-600",
  medium: "bg-sky-50 text-sky-700",
  high: "bg-amber-50 text-amber-700",
  critical: "bg-rose-50 text-rose-700",
};

const STATUS_ORDER: RecommendationStatus[] = [
  "detected",
  "reviewed",
  "accepted",
  "rejected",
  "implemented",
  "outcome_measured",
];

const PRIORITY_ORDER = ["low", "medium", "high", "critical"];

const TRANSITION_LABELS: Record<string, string> = {
  reviewed: "Mark reviewed",
  accepted: "Accept",
  implemented: "Mark implemented",
  rejected: "Reject",
};

const label = (status: string) => status.replace(/_/g, " ");

function num(value: number | null): string {
  return value === null ? "—" : String(value);
}

/** Decision Intelligence: deterministic rules in, evidence-backed
 * recommendations out, with the lifecycle and outcome tracking on show. */
export function DecisionIntelligencePage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id;
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");

  const recommendations = useQuery({
    queryKey: ["recommendations", workspaceId, statusFilter, priorityFilter],
    queryFn: () =>
      fetchRecommendations(workspaceId!, {
        status: statusFilter || undefined,
        priority: priorityFilter || undefined,
      }),
    enabled: !!workspaceId,
    retry: 1,
  });
  const summary = useQuery({
    queryKey: ["decision-summary", workspaceId],
    queryFn: () => fetchDecisionSummary(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["recommendations", workspaceId] });
    void queryClient.invalidateQueries({ queryKey: ["decision-summary", workspaceId] });
  };

  const scan = useMutation({
    mutationFn: () => scanDecisions(workspaceId!, { from, to }),
    onSuccess: invalidate,
  });
  const transition = useMutation({
    mutationFn: ({ id, status }: { id: number; status: RecommendationStatus }) =>
      transitionRecommendation(workspaceId!, id, status),
    onSuccess: invalidate,
  });
  const outcome = useMutation({
    mutationFn: ({ id, input }: { id: number; input: OutcomeInput }) =>
      recordOutcome(workspaceId!, id, input),
    onSuccess: invalidate,
  });

  if (recommendations.isLoading || summary.isLoading) {
    return <LoadingState />;
  }
  if (recommendations.isError) {
    return <ErrorState message={(recommendations.error as Error).message} />;
  }
  if (summary.isError) {
    return <ErrorState message={(summary.error as Error).message} />;
  }
  const list = recommendations.data;
  const stats = summary.data;
  if (!list || !stats) return null;

  const open =
    stats.total - (stats.statuses.rejected ?? 0) - (stats.statuses.outcome_measured ?? 0);
  const error = scan.error ? (scan.error as Error).message : null;

  return (
    <div>
      <PageHeader
        title="Decision Intelligence"
        description="Evidence-backed recommendations from deterministic local rules — anomaly, churn risk and revenue trend — with a reviewed → accepted → implemented lifecycle and outcome tracking. No paid LLM APIs."
      />

      {/* Summary strip */}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Stat
          testid="summary-total"
          label="Recommendations"
          value={String(stats.total)}
          hint={`${open} open · ${stats.statuses.rejected ?? 0} rejected · ${
            stats.statuses.outcome_measured ?? 0
          } measured`}
        />
        <Stat
          testid="summary-outcomes"
          label="Outcomes recorded"
          value={String(stats.outcomes_recorded)}
          hint={
            stats.rated > 0 ? `${stats.useful} of ${stats.rated} rated useful` : "none rated yet"
          }
        />
        <Stat
          testid="summary-usefulness"
          label="Usefulness"
          value={
            stats.usefulness_rate === null ? "—" : `${Math.round(stats.usefulness_rate * 100)}%`
          }
          hint="only explicitly rated outcomes"
        />
        <Stat
          testid="summary-delta"
          label="Avg metric delta"
          value={
            stats.avg_metric_delta === null
              ? "—"
              : `${stats.avg_metric_delta > 0 ? "+" : ""}${stats.avg_metric_delta}`
          }
          hint="after − before, where both recorded"
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Rule scan */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <PlayCircle className="h-4 w-4 text-indigo-600" aria-hidden />
            Rule scan
          </h2>
          <p className="mt-2 text-xs text-gray-500">
            Runs four local rules over the active date range: revenue trend against the previous
            period, bucket anomalies (modified z-score), buyer churn risk and growth opportunities.
            Every threshold is published in ADR-024; a rule whose recommendation is still open is
            skipped, never duplicated.
          </p>
          <button
            type="button"
            data-testid="scan-rules"
            disabled={scan.isPending || !workspaceId}
            onClick={() => scan.mutate()}
            className="mt-3 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {scan.isPending ? "Scanning…" : "Run rule scan"}
          </button>
          {scan.data && (
            <p className="mt-3 text-xs text-gray-600" data-testid="scan-note">
              {scan.data.created_count} created · {scan.data.skipped_count} skipped —{" "}
              {scan.data.note}
            </p>
          )}
          {error && (
            <p className="mt-3 text-xs text-rose-600" role="alert">
              {error}
            </p>
          )}
        </section>

        {/* Filters */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <ListChecks className="h-4 w-4 text-emerald-600" aria-hidden />
            Recommendations
            <span className="font-normal text-gray-400">{list.total} shown</span>
          </h2>
          <div className="mt-3 flex flex-wrap gap-3">
            <label className="text-xs font-medium text-gray-600">
              Status
              <select
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
                data-testid="filter-status"
                className="mt-1 block w-44 rounded border border-gray-200 px-2 py-1.5 text-sm"
              >
                <option value="">All statuses</option>
                {STATUS_ORDER.map((status) => (
                  <option key={status} value={status}>
                    {label(status)} ({stats.statuses[status] ?? 0})
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-gray-600">
              Priority
              <select
                value={priorityFilter}
                onChange={(event) => setPriorityFilter(event.target.value)}
                data-testid="filter-priority"
                className="mt-1 block w-36 rounded border border-gray-200 px-2 py-1.5 text-sm"
              >
                <option value="">All priorities</option>
                {PRIORITY_ORDER.map((priority) => (
                  <option key={priority} value={priority}>
                    {priority} ({stats.priorities[priority as keyof typeof stats.priorities] ?? 0})
                  </option>
                ))}
              </select>
            </label>
          </div>

          {list.items.length === 0 ? (
            <p className="mt-4 text-sm text-gray-500" data-testid="recommendations-empty">
              No findings for these filters — the rules found nothing worth acting on.
            </p>
          ) : (
            <ul className="mt-4 space-y-3">
              {list.items.map((rec) => (
                <RecommendationRow
                  key={rec.id}
                  rec={rec}
                  transitioning={transition.isPending && transition.variables?.id === rec.id}
                  transitionError={
                    transition.isError && transition.variables?.id === rec.id
                      ? (transition.error as Error).message
                      : null
                  }
                  outcomePending={outcome.isPending && outcome.variables?.id === rec.id}
                  outcomeError={
                    outcome.isError && outcome.variables?.id === rec.id
                      ? (outcome.error as Error).message
                      : null
                  }
                  onTransition={(status) => transition.mutate({ id: rec.id, status })}
                  onOutcome={(input) => outcome.mutate({ id: rec.id, input })}
                />
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-gray-500">{list.note}</p>
        </section>
      </div>
    </div>
  );
}

function Stat({
  testid,
  label: labelText,
  value,
  hint,
}: {
  testid: string;
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <div className="rounded-lg border border-gray-100 bg-white p-4 shadow-sm" data-testid={testid}>
      <p className="text-xs font-medium uppercase tracking-wide text-gray-400">{labelText}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-gray-900">{value}</p>
      <p className="mt-0.5 text-[11px] text-gray-500">{hint}</p>
    </div>
  );
}

function RecommendationRow({
  rec,
  transitioning,
  transitionError,
  outcomePending,
  outcomeError,
  onTransition,
  onOutcome,
}: {
  rec: Recommendation;
  transitioning: boolean;
  transitionError: string | null;
  outcomePending: boolean;
  outcomeError: string | null;
  onTransition: (status: RecommendationStatus) => void;
  onOutcome: (input: OutcomeInput) => void;
}) {
  const [addingOutcome, setAddingOutcome] = useState(false);
  const [useful, setUseful] = useState("");
  const [metricName, setMetricName] = useState("");
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [notes, setNotes] = useState("");
  const canRecordOutcome = rec.status === "implemented" || rec.status === "outcome_measured";

  return (
    <li className="rounded-md border border-gray-50 p-3" data-testid={`recommendation-${rec.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium text-gray-800">{rec.title}</span>
        <span className="flex items-center gap-1.5">
          <span
            className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${PRIORITY_STYLES[rec.priority]}`}
            data-testid={`priority-${rec.id}`}
          >
            {rec.priority}
          </span>
          <span
            className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_STYLES[rec.status]}`}
            data-testid={`status-${rec.id}`}
          >
            {label(rec.status)}
          </span>
        </span>
      </div>

      <p className="mt-1.5 text-xs text-gray-600">{rec.problem_detected}</p>

      <p className="mt-1.5 text-[11px] text-gray-500" data-testid={`evidence-${rec.id}`}>
        {rec.evidence.rule}
        {rec.evidence.metric ? ` · ${rec.evidence.metric}` : ""} · {rec.evidence.range.from} –{" "}
        {rec.evidence.range.to}
      </p>

      <ul className="mt-2 space-y-1">
        {rec.supporting_metrics.map((metric, index) => (
          <li
            key={`${metric.name}-${index}`}
            className="rounded bg-gray-50 px-2 py-1 text-xs tabular-nums text-gray-700"
            data-testid={`metric-${rec.id}-${index}`}
          >
            {[
              metric.name,
              num(metric.value),
              metric.reference !== null ? `vs ${num(metric.reference)}` : null,
              metric.change !== null ? `(${num(metric.change)})` : null,
              metric.note || null,
            ]
              .filter(Boolean)
              .join(" ")}
          </li>
        ))}
      </ul>

      <p className="mt-1.5 text-xs text-gray-600">{rec.impact_estimate}</p>
      <p className="mt-1 text-xs text-gray-600">
        <span className="font-medium text-gray-700">Next:</span> {rec.suggested_action}
      </p>
      <p className="mt-1 text-[11px] text-gray-500" data-testid={`confidence-${rec.id}`}>
        Evidence strength {num(rec.confidence)}
        {rec.resolved_at ? ` · resolved ${rec.resolved_at.slice(0, 10)}` : ""}
      </p>

      {rec.outcomes.length > 0 && (
        <ul className="mt-2 space-y-1">
          {rec.outcomes.map((outcome) => (
            <li
              key={outcome.id}
              className="rounded bg-emerald-50/60 px-2 py-1 text-xs text-emerald-800"
              data-testid={`outcome-${rec.id}-${outcome.id}`}
            >
              {outcome.was_useful === null
                ? "Not rated"
                : outcome.was_useful
                  ? "Useful"
                  : "Not useful"}
              {" · "}
              {outcome.delta === null
                ? "no metric delta"
                : `delta ${outcome.delta > 0 ? "+" : ""}${outcome.delta}`}
              {outcome.metric_name ? ` · ${outcome.metric_name}` : ""}
              {outcome.notes ? ` · ${outcome.notes}` : ""}
            </li>
          ))}
        </ul>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-2">
        {rec.allowed_transitions.map((status) => (
          <button
            key={status}
            type="button"
            data-testid={`transition-${rec.id}-${status}`}
            disabled={transitioning}
            onClick={() => onTransition(status)}
            className="rounded border border-gray-200 bg-white px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50"
          >
            {TRANSITION_LABELS[status] ?? label(status)}
          </button>
        ))}
        {canRecordOutcome && !addingOutcome && (
          <button
            type="button"
            data-testid={`open-outcome-${rec.id}`}
            onClick={() => setAddingOutcome(true)}
            className="flex items-center gap-1 rounded border border-emerald-200 bg-white px-2 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-50"
          >
            <ThumbsUp className="h-3 w-3" aria-hidden />
            {rec.outcomes.length > 0 ? "Record another outcome" : "Record outcome"}
          </button>
        )}
      </div>

      {transitionError && (
        <p className="mt-1.5 text-xs text-rose-600" role="alert">
          {transitionError}
        </p>
      )}

      {addingOutcome && canRecordOutcome && (
        <form
          className="mt-2 rounded-md bg-gray-50 p-3"
          onSubmit={(event) => {
            event.preventDefault();
            onOutcome({
              was_useful: useful === "" ? null : useful === "true",
              metric_name: metricName.trim(),
              metric_before: before === "" ? null : Number(before),
              metric_after: after === "" ? null : Number(after),
              notes: notes.trim(),
            });
            setUseful("");
            setMetricName("");
            setBefore("");
            setAfter("");
            setNotes("");
            setAddingOutcome(false);
          }}
        >
          <div className="flex flex-wrap items-end gap-2">
            <label className="w-32 text-xs font-medium text-gray-600">
              Was it useful?
              <select
                value={useful}
                onChange={(event) => setUseful(event.target.value)}
                className="mt-1 block w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
              >
                <option value="">Not rated yet</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </label>
            <label className="flex-1 basis-36 text-xs font-medium text-gray-600">
              Metric name
              <input
                value={metricName}
                onChange={(event) => setMetricName(event.target.value)}
                className="mt-1 w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
                placeholder="revenue"
              />
            </label>
            <label className="w-24 text-xs font-medium text-gray-600">
              Before
              <input
                type="number"
                step="any"
                value={before}
                onChange={(event) => setBefore(event.target.value)}
                className="mt-1 w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
              />
            </label>
            <label className="w-24 text-xs font-medium text-gray-600">
              After
              <input
                type="number"
                step="any"
                value={after}
                onChange={(event) => setAfter(event.target.value)}
                className="mt-1 w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
              />
            </label>
            <button
              type="submit"
              disabled={outcomePending}
              data-testid={`submit-outcome-${rec.id}`}
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {outcomePending ? "Saving…" : "Save outcome"}
            </button>
            <button
              type="button"
              onClick={() => setAddingOutcome(false)}
              className="rounded border border-gray-200 bg-white px-3 py-1.5 text-xs text-gray-500"
            >
              Cancel
            </button>
          </div>
          <p className="mt-1.5 text-[11px] text-gray-500">
            Unrated outcomes stay unrated — the summary never guesses. Before and after must be
            given together.
          </p>
          {outcomeError && (
            <p className="mt-1.5 text-xs text-rose-600" role="alert">
              {outcomeError}
            </p>
          )}
        </form>
      )}
    </li>
  );
}
