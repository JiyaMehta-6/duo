import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Gauge, ListChecks, Rocket, Target } from "lucide-react";
import { useState } from "react";
import {
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useDateRange } from "../../app/DateRangeProvider";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { ErrorState, LoadingState } from "../../components/common/states";
import {
  addStory,
  createFeature,
  fetchBacklog,
  fetchExperiments,
  fetchMatrix,
  fetchReleases,
  fetchRoadmap,
} from "../../services/studio";
import type { Feature, Stage } from "../../types/studio";

const STAGE_STYLES: Record<string, string> = {
  idea: "bg-gray-100 text-gray-600",
  planned: "bg-sky-50 text-sky-700",
  in_progress: "bg-amber-50 text-amber-700",
  released: "bg-emerald-50 text-emerald-700",
  retired: "bg-rose-50 text-rose-600",
};

const QUADRANT_STYLES: Record<string, { fill: string; label: string }> = {
  quick_win: { fill: "#10b981", label: "Quick win" },
  big_bet: { fill: "#6366f1", label: "Big bet" },
  fill_in: { fill: "#f59e0b", label: "Fill-in" },
  time_sink: { fill: "#f43f5e", label: "Time sink" },
};

/** Product Management Studio: backlog, RICE, roadmap, releases, experiments. */
export function ProductManagementPage() {
  const { current } = useWorkspaces();
  const { from, to } = useDateRange();
  const workspaceId = current?.id;
  const queryClient = useQueryClient();

  const backlog = useQuery({
    queryKey: ["backlog", workspaceId],
    queryFn: () => fetchBacklog(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });
  const matrix = useQuery({
    queryKey: ["rice-matrix", workspaceId],
    queryFn: () => fetchMatrix(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });
  const roadmap = useQuery({
    queryKey: ["roadmap", workspaceId],
    queryFn: () => fetchRoadmap(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });
  const releases = useQuery({
    queryKey: ["releases", workspaceId, from, to],
    queryFn: () => fetchReleases(workspaceId!, { from, to }),
    enabled: !!workspaceId,
    retry: 1,
  });
  const experiments = useQuery({
    queryKey: ["experiments", workspaceId],
    queryFn: () => fetchExperiments(workspaceId!),
    enabled: !!workspaceId,
    retry: 1,
  });

  const create = useMutation({
    mutationFn: (input: {
      title: string;
      reach: number;
      impact: number;
      confidence: number;
      effort: number;
    }) => createFeature(workspaceId!, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["backlog", workspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["rice-matrix", workspaceId] });
      void queryClient.invalidateQueries({ queryKey: ["roadmap", workspaceId] });
    },
  });
  const story = useMutation({
    mutationFn: ({
      featureId,
      title,
      criteria,
    }: {
      featureId: number;
      title: string;
      criteria: string[];
    }) =>
      addStory(workspaceId!, featureId, {
        title,
        acceptance_criteria: criteria,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["backlog", workspaceId] });
    },
  });

  if (
    backlog.isLoading ||
    matrix.isLoading ||
    roadmap.isLoading ||
    releases.isLoading ||
    experiments.isLoading
  ) {
    return <LoadingState />;
  }
  if (backlog.isError) {
    return <ErrorState message={(backlog.error as Error).message} />;
  }
  const backlogData = backlog.data;
  const matrixData = matrix.data;
  const roadmapData = roadmap.data;
  const releasesData = releases.data;
  const experimentData = experiments.data;
  if (!backlogData || !matrixData || !roadmapData || !releasesData || !experimentData) {
    return null;
  }

  return (
    <div>
      <PageHeader
        title="Product Management Studio"
        description="Backlog with user stories, RICE scoring with the calculation on show, impact/effort matrix, roadmap milestones, post-release monitoring and locally computed experiment statistics."
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Backlog */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm xl:col-span-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <ListChecks className="h-4 w-4 text-indigo-600" aria-hidden />
            Backlog
            <span className="font-normal text-gray-400">
              {backlogData.total} items · {backlogData.formula}
            </span>
          </h2>

          <NewFeatureForm
            pending={create.isPending}
            error={create.isError ? (create.error as Error).message : null}
            onSubmit={(input) => create.mutate(input)}
          />

          {backlogData.items.length === 0 ? (
            <p className="mt-4 text-sm text-gray-500" data-testid="backlog-empty">
              No features yet — add one to start prioritising.
            </p>
          ) : (
            <ul className="mt-4 space-y-3">
              {backlogData.items.map((feature) => (
                <FeatureRow
                  key={feature.id}
                  feature={feature}
                  storyPending={story.isPending && story.variables?.featureId === feature.id}
                  storyError={story.isError ? (story.error as Error).message : null}
                  onAddStory={(title, criteria) =>
                    story.mutate({ featureId: feature.id, title, criteria })
                  }
                />
              ))}
            </ul>
          )}
        </section>

        {/* Impact / effort matrix */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <Target className="h-4 w-4 text-emerald-600" aria-hidden />
            Impact / effort matrix
          </h2>
          {matrixData.points.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500" data-testid="matrix-empty">
              {matrixData.note}
            </p>
          ) : (
            <>
              <div className="mt-3 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis
                      type="number"
                      dataKey="effort"
                      name="Effort"
                      tick={{ fontSize: 10 }}
                      stroke="#94a3b8"
                      label={{ value: "effort", position: "insideBottomRight", fontSize: 10 }}
                    />
                    <YAxis
                      type="number"
                      dataKey="impact"
                      name="Impact"
                      tick={{ fontSize: 10 }}
                      stroke="#94a3b8"
                      width={40}
                      label={{ value: "impact", angle: -90, position: "insideLeft", fontSize: 10 }}
                    />
                    <Tooltip
                      cursor={{ strokeDasharray: "3 3" }}
                      formatter={(value, name) => [String(value), String(name)]}
                    />
                    <ReferenceLine
                      x={matrixData.median_effort}
                      stroke="#cbd5e1"
                      strokeDasharray="4 4"
                    />
                    <ReferenceLine
                      y={matrixData.median_impact}
                      stroke="#cbd5e1"
                      strokeDasharray="4 4"
                    />
                    {Object.entries(QUADRANT_STYLES).map(([quadrant, style]) => (
                      <Scatter
                        key={quadrant}
                        name={style.label}
                        data={matrixData.points.filter((point) => point.quadrant === quadrant)}
                        fill={style.fill}
                        dataKey="effort"
                      />
                    ))}
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-2 flex flex-wrap gap-2 text-[11px]">
                {Object.entries(QUADRANT_STYLES).map(([quadrant, style]) => (
                  <li key={quadrant} className="flex items-center gap-1 text-gray-600">
                    <span
                      className="inline-block h-2 w-2 rounded-full"
                      style={{ backgroundColor: style.fill }}
                      aria-hidden
                    />
                    {style.label} (
                    {matrixData.points.filter((point) => point.quadrant === quadrant).length})
                  </li>
                ))}
              </ul>
            </>
          )}
          {matrixData.points.length > 0 ? (
            <p className="mt-3 text-xs text-gray-500">{matrixData.note}</p>
          ) : null}
        </section>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Roadmap */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <Rocket className="h-4 w-4 text-sky-600" aria-hidden />
            Roadmap
            <span className="font-normal text-gray-400">
              {roadmapData.unassigned_features} unassigned
            </span>
          </h2>
          {roadmapData.milestones.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500" data-testid="roadmap-empty">
              No milestones yet — group the backlog into dated milestones.
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {roadmapData.milestones.map((milestone) => (
                <li
                  key={milestone.id}
                  className="rounded-md border border-gray-50 bg-gray-50/50 p-3"
                  data-testid={`milestone-${milestone.id}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-gray-800">{milestone.name}</span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-gray-500">
                      {milestone.status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-gray-500">
                    {milestone.target_date ?? "no target date"} · {milestone.feature_count} feature
                    {milestone.feature_count === 1 ? "" : "s"} · RICE {milestone.total_rice}
                  </p>
                  <ul className="mt-2 space-y-1">
                    {milestone.features.map((feature) => (
                      <li
                        key={feature.id}
                        className="flex items-center justify-between text-xs text-gray-600"
                      >
                        <span>{feature.title}</span>
                        <span className="tabular-nums">{feature.rice_score}</span>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Releases */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <Gauge className="h-4 w-4 text-violet-600" aria-hidden />
            Post-release monitoring
          </h2>
          {releasesData.releases.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500" data-testid="releases-empty">
              Nothing released in this range yet.
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {releasesData.releases.map((release) => (
                <li
                  key={release.feature_request_id}
                  className="rounded-md border border-gray-50 p-3"
                  data-testid={`release-${release.feature_request_id}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-gray-800">{release.title}</span>
                    <span className="text-xs text-gray-400">{release.released_on}</span>
                  </div>
                  {release.usage === null ? (
                    <p className="mt-1 text-xs text-amber-600">{release.note}</p>
                  ) : (
                    <div className="mt-1.5 flex gap-3 text-xs text-gray-600">
                      <span data-testid={`usage-users-${release.feature_request_id}`}>
                        {release.usage.users} users
                      </span>
                      <span>{release.usage.usage} uses</span>
                      <span data-testid={`usage-adoption-${release.feature_request_id}`}>
                        {release.usage.adoption_rate === null
                          ? "adoption n/a"
                          : `${(release.usage.adoption_rate * 100).toFixed(0)}% adoption`}
                      </span>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-gray-500">{releasesData.note}</p>
        </section>

        {/* Experiments */}
        <section className="rounded-lg border border-gray-100 bg-white p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
            <FlaskConical className="h-4 w-4 text-rose-600" aria-hidden />
            Experiments
          </h2>
          {experimentData.length === 0 ? (
            <p className="mt-3 text-sm text-gray-500" data-testid="experiments-empty">
              No experiments recorded yet.
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {experimentData.map((experiment) => (
                <li
                  key={experiment.id}
                  className="rounded-md border border-gray-50 p-3"
                  data-testid={`experiment-${experiment.id}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-gray-800">{experiment.name}</span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-gray-500">
                      {experiment.status}
                    </span>
                  </div>
                  <table className="mt-2 w-full text-xs">
                    <thead>
                      <tr className="text-left text-[10px] uppercase text-gray-400">
                        <th className="py-0.5 font-medium">Variant</th>
                        <th className="py-0.5 text-right font-medium">n</th>
                        <th className="py-0.5 text-right font-medium">Rate</th>
                        <th className="py-0.5 text-right font-medium">Lift</th>
                        <th className="py-0.5 text-right font-medium">p</th>
                      </tr>
                    </thead>
                    <tbody>
                      {experiment.results.map((result) => (
                        <tr key={result.id} className="border-t border-gray-50">
                          <td className="py-1">
                            {result.variant}
                            {result.is_significant && (
                              <span
                                className="ml-1 rounded bg-emerald-50 px-1 text-[10px] text-emerald-700"
                                data-testid={`significant-${experiment.id}-${result.variant}`}
                              >
                                significant
                              </span>
                            )}
                          </td>
                          <td className="py-1 text-right tabular-nums">{result.sample_size}</td>
                          <td className="py-1 text-right tabular-nums">
                            {(result.conversion_rate * 100).toFixed(1)}%
                          </td>
                          <td className="py-1 text-right tabular-nums">
                            {result.lift === null ? "—" : `${(result.lift * 100).toFixed(1)}%`}
                          </td>
                          <td className="py-1 text-right tabular-nums">
                            {result.p_value === null
                              ? "—"
                              : result.p_value < 0.001
                                ? "<0.001"
                                : result.p_value.toFixed(3)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-1.5 text-[11px] text-gray-500">{experiment.note}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

function NewFeatureForm({
  pending,
  error,
  onSubmit,
}: {
  pending: boolean;
  error: string | null;
  onSubmit: (input: {
    title: string;
    reach: number;
    impact: number;
    confidence: number;
    effort: number;
  }) => void;
}) {
  const [title, setTitle] = useState("");
  const [reach, setReach] = useState("100");
  const [impact, setImpact] = useState("1");
  const [confidence, setConfidence] = useState("0.5");
  const [effort, setEffort] = useState("1");

  return (
    <form
      className="mt-4 rounded-md bg-gray-50 p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (!title.trim()) return;
        onSubmit({
          title: title.trim(),
          reach: Number(reach),
          impact: Number(impact),
          confidence: Number(confidence),
          effort: Number(effort),
        });
        setTitle("");
      }}
    >
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex-1 basis-44 text-xs font-medium text-gray-600">
          Feature title
          <input
            required
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            className="mt-1 w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
            placeholder="Export centre"
          />
        </label>
        <NumberField label="Reach" value={reach} onChange={setReach} />
        <NumberField label="Impact" value={impact} onChange={setImpact} />
        <NumberField label="Confidence" value={confidence} onChange={setConfidence} />
        <NumberField label="Effort" value={effort} onChange={setEffort} />
        <button
          type="submit"
          disabled={pending}
          className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {pending ? "Adding…" : "Add feature"}
        </button>
      </div>
      <p className="mt-1.5 text-[11px] text-gray-500">
        The score is computed server-side: (reach × impact × confidence) ÷ effort.
      </p>
      {error && (
        <p className="mt-1.5 text-xs text-rose-600" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

function NumberField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="w-20 text-xs font-medium text-gray-600">
      {label}
      <input
        type="number"
        step="any"
        min="0"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 w-full rounded border border-gray-200 px-2 py-1.5 text-sm"
      />
    </label>
  );
}

function FeatureRow({
  feature,
  storyPending,
  storyError,
  onAddStory,
}: {
  feature: Feature;
  storyPending: boolean;
  storyError: string | null;
  onAddStory: (title: string, criteria: string[]) => void;
}) {
  const [adding, setAdding] = useState(false);
  const [storyTitle, setStoryTitle] = useState("");
  const [criteria, setCriteria] = useState("");

  return (
    <li className="rounded-md border border-gray-50 p-3" data-testid={`feature-${feature.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium text-gray-800">{feature.title}</span>
        <span
          className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${STAGE_STYLES[feature.stage]}`}
          data-testid={`stage-${feature.id}`}
        >
          {(feature.stage as Stage).replace("_", " ")}
        </span>
      </div>
      <p className="mt-1 text-xs text-gray-500">
        <span
          className={`rounded px-1 ${feature.evidence.resolved ? "bg-emerald-50 text-emerald-700" : "bg-gray-100 text-gray-500"}`}
          data-testid={`evidence-${feature.id}`}
        >
          {feature.evidence.source}
          {feature.evidence.resolved && feature.evidence.label
            ? ` · ${feature.evidence.label}`
            : ""}
        </span>{" "}
        <span data-testid={`evidence-note-${feature.id}`}>{feature.evidence.note}</span>
      </p>
      <p className="mt-1.5 text-xs tabular-nums text-gray-700" data-testid={`rice-${feature.id}`}>
        <span className="font-semibold">{feature.rice.score}</span> = ({feature.rice.reach} ×{" "}
        {feature.rice.impact} × {feature.rice.confidence}) ÷ {feature.rice.effort}
      </p>

      <ul className="mt-2 space-y-1">
        {feature.stories.map((story) => (
          <li
            key={story.id}
            className="flex items-center justify-between rounded bg-gray-50 px-2 py-1 text-xs text-gray-600"
            data-testid={`story-${story.id}`}
          >
            <span>
              {story.title} · {story.acceptance_criteria.length} criteria
            </span>
            <span className="text-gray-400">{story.status}</span>
          </li>
        ))}
      </ul>

      {adding ? (
        <form
          className="mt-2 flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            const lines = criteria
              .split("\n")
              .map((line) => line.trim())
              .filter(Boolean);
            if (!storyTitle.trim() || lines.length === 0) return;
            onAddStory(storyTitle.trim(), lines);
            setStoryTitle("");
            setCriteria("");
            setAdding(false);
          }}
        >
          <label className="flex-1 basis-40 text-xs font-medium text-gray-600">
            Story title
            <input
              required
              value={storyTitle}
              onChange={(event) => setStoryTitle(event.target.value)}
              className="mt-1 w-full rounded border border-gray-200 px-2 py-1 text-sm"
              placeholder="Download CSV"
            />
          </label>
          <label className="flex-1 basis-56 text-xs font-medium text-gray-600">
            Acceptance criteria (one per line)
            <textarea
              required
              rows={2}
              value={criteria}
              onChange={(event) => setCriteria(event.target.value)}
              className="mt-1 w-full rounded border border-gray-200 px-2 py-1 text-sm"
              placeholder={"CSV downloads when clicked"}
            />
          </label>
          <button
            type="submit"
            disabled={storyPending}
            className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            {storyPending ? "Saving…" : "Save story"}
          </button>
          <button
            type="button"
            onClick={() => setAdding(false)}
            className="rounded-md border border-gray-200 px-3 py-1.5 text-xs text-gray-500"
          >
            Cancel
          </button>
          {storyError && (
            <p className="w-full text-xs text-rose-600" role="alert">
              {storyError}
            </p>
          )}
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setAdding(true)}
          className="mt-2 text-xs font-medium text-indigo-600 hover:text-indigo-800"
        >
          + Add user story
        </button>
      )}
    </li>
  );
}
