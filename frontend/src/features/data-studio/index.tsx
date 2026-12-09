import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useWorkspaces } from "../../app/WorkspaceProvider";
import { PageHeader } from "../../components/common/PageHeader";
import { EmptyState, ErrorState, LoadingState } from "../../components/common/states";
import { ApiError } from "../../services/api";
import {
  commitImport,
  createDataset,
  createImport,
  deleteDataset,
  fetchDataset,
  fetchDatasets,
  fetchDatasetFields,
  fetchPreview,
  fetchVersion,
} from "../../services/dataStudio";
import type {
  CommitResult,
  DataImport,
  Dataset,
  DatasetKind,
  DatasetKindInfo,
  QualityReport,
} from "../../types/dataStudio";

/** Every kind the API accepts; labels come from the metadata endpoint. */
const KIND_VALUES: DatasetKind[] = [
  "custom",
  "customers",
  "products",
  "transactions",
  "accounts",
  "subscriptions",
  "events",
  "competitors",
  "features",
];

function useDatasetKinds(workspaceId: number) {
  return useQuery({
    queryKey: ["dataset-fields", workspaceId],
    queryFn: () => fetchDatasetFields(workspaceId),
  });
}

function kindLabel(kinds: DatasetKindInfo[] | undefined, value: DatasetKind): string {
  return kinds?.find((kind) => kind.value === value)?.label ?? value;
}

function ScoreBadge({ score }: { score: number | null }) {
  if (score === null) {
    return <span className="text-xs text-gray-400">Not scored</span>;
  }
  const percent = Math.round(score * 100);
  const tone =
    percent >= 90
      ? "bg-success-50 text-success-600"
      : percent >= 70
        ? "bg-warning-50 text-warning-600"
        : "bg-danger-50 text-danger-600";
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${tone}`}>{percent}%</span>;
}

function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "completed"
      ? "bg-success-50 text-success-600"
      : status === "failed"
        ? "bg-danger-50 text-danger-600"
        : "bg-gray-100 text-gray-600";
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${tone}`}>{status}</span>;
}

function QualityBars({ quality }: { quality: QualityReport }) {
  const metrics = [
    ["Completeness", quality.completeness],
    ["Validity", quality.validity],
    ["Uniqueness", quality.uniqueness],
    ["Consistency", quality.consistency],
  ] as const;

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {metrics.map(([label, value]) => {
        const percent = Math.round(value * 100);
        return (
          <div key={label}>
            <div className="flex justify-between text-xs">
              <span className="text-gray-600">{label}</span>
              <span className="font-medium text-gray-800">{percent}%</span>
            </div>
            <div
              className="mt-1 h-1.5 overflow-hidden rounded bg-gray-100"
              role="progressbar"
              aria-label={label}
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div className="h-full rounded bg-accent-600" style={{ width: `${percent}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function formatDate(value: string): string {
  return new Date(value).toISOString().slice(0, 10);
}

/** Upload form that creates a dataset from a file (analyst+). */
function UploadPanel({
  workspaceId,
  onUploaded,
}: {
  workspaceId: number;
  onUploaded: (dataset: Dataset, record: DataImport) => void;
}) {
  const kindsQuery = useDatasetKinds(workspaceId);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<DatasetKind>("custom");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function upload() {
    if (!file || busy) return;
    setBusy(true);
    setError(null);
    try {
      const displayName = name.trim() || file.name.replace(/\.[^.]+$/, "");
      const created = await createDataset(workspaceId, file, displayName, kind);
      setFile(null);
      setName("");
      if (inputRef.current) inputRef.current.value = "";
      onUploaded(created.dataset, created.import_record);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not upload the file");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded border border-gray-200 bg-white p-5" aria-label="Import a file">
      <h2 className="text-sm font-semibold text-gray-800">Import a file</h2>
      <p className="mt-1 text-xs text-gray-500">
        CSV, TSV or Excel (.xlsx), up to 25 MB. Nothing enters the dataset until you map the columns
        and commit.
      </p>
      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        <label className="block sm:col-span-2">
          <span className="mb-1 block text-xs font-medium text-gray-600">File</span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.tsv,.tab,.txt,.xlsx,.xlsm"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="block w-full rounded border border-gray-300 px-3 py-1.5 text-sm file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-gray-100 file:px-3 file:py-1 file:text-xs file:font-medium"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">Dataset kind</span>
          <select
            value={kind}
            onChange={(event) => setKind(event.target.value as DatasetKind)}
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm"
          >
            {KIND_VALUES.map((value) => (
              <option key={value} value={value}>
                {kindLabel(kindsQuery.data, value)}
              </option>
            ))}
          </select>
        </label>
        <label className="block sm:col-span-2">
          <span className="mb-1 block text-xs font-medium text-gray-600">Dataset name</span>
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Defaults to the file name"
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm"
          />
        </label>
        <div className="flex items-end">
          <button
            type="button"
            onClick={() => void upload()}
            disabled={!file || busy}
            className="rounded bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {busy ? "Uploading…" : "Upload & map columns"}
          </button>
        </div>
      </div>
      {error ? (
        <p className="mt-3 text-xs text-danger-600" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}

/** Upload form that stages the next version of an existing dataset. */
function NewVersionPanel({
  workspaceId,
  dataset,
  onUploaded,
}: {
  workspaceId: number;
  dataset: Dataset;
  onUploaded: (dataset: Dataset, record: DataImport) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function upload() {
    if (!file || busy) return;
    setBusy(true);
    setError(null);
    try {
      const record = await createImport(workspaceId, dataset.id, file);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      onUploaded(dataset, record);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not upload the file");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded border border-gray-200 bg-white p-5">
      <h2 className="text-sm font-semibold text-gray-800">Upload a new version</h2>
      <p className="mt-1 text-xs text-gray-500">
        The current version stays intact until the new file is validated and committed.
      </p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-gray-600">New version file</span>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.tsv,.tab,.txt,.xlsx,.xlsm"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="block rounded border border-gray-300 px-3 py-1.5 text-sm file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-gray-100 file:px-3 file:py-1 file:text-xs file:font-medium"
          />
        </label>
        <button
          type="button"
          onClick={() => void upload()}
          disabled={!file || busy}
          className="rounded bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
        >
          {busy ? "Uploading…" : "Stage new version"}
        </button>
      </div>
      {error ? (
        <p className="mt-3 text-xs text-danger-600" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}

/** Mapping screen: one control per source column, then validate and commit. */
function MappingScreen({
  workspaceId,
  dataset,
  record,
  onDone,
  onCancel,
}: {
  workspaceId: number;
  dataset: Dataset;
  record: DataImport;
  onDone: (datasetId: number) => void;
  onCancel: () => void;
}) {
  const queryClient = useQueryClient();
  const kindsQuery = useDatasetKinds(workspaceId);
  const [mapping, setMapping] = useState<Record<string, string>>(() => ({
    ...record.profile.suggested_mapping,
  }));
  const [result, setResult] = useState<CommitResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"check" | "commit" | null>(null);

  const kindInfo = kindsQuery.data?.find((kind) => kind.value === dataset.kind);
  const targets = Object.values(mapping).filter((value) => value !== "");
  const missing = (kindInfo?.fields ?? []).filter(
    (field) => field.required && !targets.includes(field.name),
  );
  const canRun = missing.length === 0 && busy === null;

  async function run(dryRun: boolean) {
    setBusy(dryRun ? "check" : "commit");
    setError(null);
    try {
      const outcome = await commitImport(workspaceId, record.id, mapping, dryRun);
      setResult(outcome);
      if (!dryRun && outcome.status === "completed") {
        queryClient.invalidateQueries({ queryKey: ["datasets", workspaceId] });
        queryClient.invalidateQueries({ queryKey: ["dataset", workspaceId] });
        queryClient.invalidateQueries({ queryKey: ["preview", workspaceId] });
        queryClient.invalidateQueries({ queryKey: ["version", workspaceId] });
        onDone(dataset.id);
      }
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : "Could not validate the import");
    } finally {
      setBusy(null);
    }
  }

  const columns = record.profile.columns;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Map & validate columns"
        description={`${record.filename} · ${record.profile.total_rows} rows · ${columns.length} columns detected. Choose which DUO field each column feeds, then validate before committing.`}
        actions={
          <button
            type="button"
            onClick={onCancel}
            className="rounded border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Back to datasets
          </button>
        }
      />

      <section className="rounded border border-gray-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-gray-800">Column mapping</h2>
        {kindsQuery.isPending ? (
          <div className="mt-4">
            <LoadingState label="Loading field definitions…" />
          </div>
        ) : kindsQuery.isError ? (
          <div className="mt-4">
            <ErrorState
              message={kindsQuery.error.message}
              onRetry={() => void kindsQuery.refetch()}
            />
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                  <th className="py-2 pr-4 font-medium">Source column</th>
                  <th className="py-2 pr-4 font-medium">Detected</th>
                  <th className="py-2 pr-4 font-medium">Nulls</th>
                  <th className="py-2 pr-4 font-medium">Distinct</th>
                  <th className="py-2 pr-4 font-medium">Sample</th>
                  <th className="py-2 font-medium">Target field</th>
                </tr>
              </thead>
              <tbody>
                {columns.map((column) => (
                  <tr key={column.name} className="border-b border-gray-100">
                    <td className="py-2.5 pr-4 font-medium text-gray-800">{column.name}</td>
                    <td className="py-2.5 pr-4 text-xs text-gray-600">{column.inferred_type}</td>
                    <td className="py-2.5 pr-4 text-xs text-gray-600">{column.null_count}</td>
                    <td className="py-2.5 pr-4 text-xs text-gray-600">{column.distinct_count}</td>
                    <td className="py-2.5 pr-4 text-xs text-gray-500">
                      {column.sample_values.slice(0, 3).join(", ") || "—"}
                    </td>
                    <td className="py-2.5">
                      {dataset.kind === "custom" ? (
                        <input
                          aria-label={`Target for ${column.name}`}
                          value={mapping[column.name] ?? ""}
                          onChange={(event) =>
                            setMapping({ ...mapping, [column.name]: event.target.value })
                          }
                          placeholder="Leave empty to skip"
                          className="w-44 rounded border border-gray-300 px-2 py-1 text-sm"
                        />
                      ) : (
                        <select
                          aria-label={`Target for ${column.name}`}
                          value={mapping[column.name] ?? ""}
                          onChange={(event) =>
                            setMapping({ ...mapping, [column.name]: event.target.value })
                          }
                          className="w-56 rounded border border-gray-300 px-2 py-1 text-sm"
                        >
                          <option value="">Skip this column</option>
                          {(kindInfo?.fields ?? []).map((field) => (
                            <option key={field.name} value={field.name}>
                              {field.label}
                              {field.required ? " (required)" : ""}
                            </option>
                          ))}
                        </select>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {missing.length > 0 ? (
          <p className="mt-3 rounded border border-warning-600/30 bg-warning-50 px-3 py-2 text-xs text-warning-600">
            Required field{missing.length > 1 ? "s" : ""} not mapped:{" "}
            {missing.map((field) => `${field.label} (${field.name})`).join(", ")}. The import cannot
            run until {missing.length > 1 ? "they are" : "it is"} assigned.
          </p>
        ) : null}

        <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-gray-100 pt-4">
          <button
            type="button"
            onClick={() => void run(true)}
            disabled={!canRun}
            className="rounded border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
          >
            {busy === "check" ? "Validating…" : "Validate only"}
          </button>
          <button
            type="button"
            onClick={() => void run(false)}
            disabled={!canRun}
            className="rounded bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {busy === "commit" ? "Committing…" : "Commit import"}
          </button>
          <span className="text-xs text-gray-500">
            Validate shows what would happen; commit writes the new version.
          </span>
        </div>

        {error ? (
          <p className="mt-3 text-xs text-danger-600" role="alert">
            {error}
          </p>
        ) : null}
      </section>

      {result ? (
        <section className="rounded border border-gray-200 bg-white p-5">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-sm font-semibold text-gray-800">
              {result.dry_run ? "Validation result" : "Commit result"}
            </h2>
            <StatusBadge status={result.status} />
            {result.quality ? <ScoreBadge score={result.quality.score} /> : null}
          </div>
          <p
            className={`mt-2 text-sm ${result.status === "completed" ? "text-success-600" : "text-danger-600"}`}
          >
            {result.message}
          </p>
          <div className="mt-3 grid gap-3 text-sm sm:grid-cols-3">
            <div className="rounded bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500">Rows read</p>
              <p className="font-medium text-gray-800">{result.rows_total}</p>
            </div>
            <div className="rounded bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500">
                {result.dry_run ? "Would import" : "Imported"}
              </p>
              <p className="font-medium text-success-600">{result.rows_valid}</p>
            </div>
            <div className="rounded bg-gray-50 px-3 py-2">
              <p className="text-xs text-gray-500">Rejected</p>
              <p className="font-medium text-danger-600">{result.rows_rejected}</p>
            </div>
          </div>
          {result.quality ? (
            <div className="mt-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                Quality of the imported rows
              </h3>
              <div className="mt-2">
                <QualityBars quality={result.quality} />
              </div>
            </div>
          ) : null}
          {result.issues.length > 0 ? (
            <div className="mt-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                First problems
              </h3>
              <table className="mt-2 w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-gray-200 text-gray-500">
                    <th className="py-1 pr-3 font-medium">Row</th>
                    <th className="py-1 pr-3 font-medium">Column</th>
                    <th className="py-1 font-medium">Problem</th>
                  </tr>
                </thead>
                <tbody>
                  {result.issues.slice(0, 10).map((issue) => (
                    <tr key={`${issue.row}-${issue.column}`} className="border-b border-gray-100">
                      <td className="py-1 pr-3 text-gray-600">{issue.row}</td>
                      <td className="py-1 pr-3 text-gray-600">{issue.column}</td>
                      <td className="py-1 text-gray-800">{issue.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {result.issue_count > result.issues.length ? (
                <p className="mt-2 text-xs text-gray-500">
                  …and {result.issue_count - result.issues.length} more problems
                </p>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

/** Dataset detail: version history, quality report and data preview. */
function DetailView({
  workspaceId,
  datasetId,
  canWrite,
  canDelete,
  onBack,
  onUploaded,
}: {
  workspaceId: number;
  datasetId: number;
  canWrite: boolean;
  canDelete: boolean;
  onBack: () => void;
  onUploaded: (dataset: Dataset, record: DataImport) => void;
}) {
  const queryClient = useQueryClient();
  const detailQuery = useQuery({
    queryKey: ["dataset", workspaceId, datasetId],
    queryFn: () => fetchDataset(workspaceId, datasetId),
  });
  const currentVersion = detailQuery.data?.current_version ?? 0;
  const hasVersion = currentVersion >= 1;
  const previewQuery = useQuery({
    queryKey: ["preview", workspaceId, datasetId],
    queryFn: () => fetchPreview(workspaceId, datasetId),
    enabled: hasVersion,
  });
  const versionQuery = useQuery({
    queryKey: ["version", workspaceId, datasetId, currentVersion],
    queryFn: () => fetchVersion(workspaceId, datasetId, currentVersion),
    enabled: hasVersion,
  });
  const kindsQuery = useDatasetKinds(workspaceId);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await deleteDataset(workspaceId, datasetId);
      queryClient.invalidateQueries({ queryKey: ["datasets", workspaceId] });
      onBack();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete the dataset");
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  }

  if (detailQuery.isPending) return <LoadingState label="Loading dataset…" />;
  if (detailQuery.isError) {
    return (
      <ErrorState message={detailQuery.error.message} onRetry={() => void detailQuery.refetch()} />
    );
  }

  const dataset = detailQuery.data;
  const quality = versionQuery.data?.quality;

  return (
    <div className="space-y-6">
      <PageHeader
        title={dataset.name}
        description={`${kindLabel(kindsQuery.data, dataset.kind)} · ${dataset.source_type.toUpperCase()} source · ${dataset.row_count} rows in version ${dataset.current_version || "—"}.`}
        actions={
          <>
            <button
              type="button"
              onClick={onBack}
              className="rounded border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              Back to datasets
            </button>
            {canDelete ? (
              confirming ? (
                <button
                  type="button"
                  onClick={() => void remove()}
                  disabled={busy}
                  className="rounded bg-danger-600 px-3 py-1.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
                >
                  {busy ? "Deleting…" : "Confirm delete"}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirming(true)}
                  className="rounded border border-danger-600/40 bg-white px-3 py-1.5 text-sm font-medium text-danger-600 hover:bg-danger-50"
                >
                  Delete dataset
                </button>
              )
            ) : null}
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <StatusBadge status={dataset.status} />
        <ScoreBadge score={dataset.score} />
        <span className="text-xs text-gray-500">Created {formatDate(dataset.created_at)}</span>
      </div>

      {error ? (
        <p className="text-xs text-danger-600" role="alert">
          {error}
        </p>
      ) : null}

      {canWrite ? (
        <NewVersionPanel workspaceId={workspaceId} dataset={dataset} onUploaded={onUploaded} />
      ) : null}

      <section className="rounded border border-gray-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-gray-800">Version history</h2>
        {dataset.versions.length === 0 ? (
          <p className="mt-3 text-sm text-gray-500">
            No committed version yet - stage a file above and commit it to create version 1.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                  <th className="py-2 pr-4 font-medium">Version</th>
                  <th className="py-2 pr-4 font-medium">Rows</th>
                  <th className="py-2 pr-4 font-medium">Quality</th>
                  <th className="py-2 pr-4 font-medium">Created</th>
                  <th className="py-2 font-medium">Checksum</th>
                </tr>
              </thead>
              <tbody>
                {dataset.versions.map((version) => (
                  <tr key={version.id} className="border-b border-gray-100">
                    <td className="py-2.5 pr-4 font-medium text-gray-800">v{version.version}</td>
                    <td className="py-2.5 pr-4 text-gray-600">{version.row_count}</td>
                    <td className="py-2.5 pr-4">
                      <ScoreBadge score={version.score} />
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-gray-500">
                      {formatDate(version.created_at)}
                    </td>
                    <td className="py-2.5 font-mono text-xs text-gray-500">
                      {version.checksum.slice(0, 12)}…
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {hasVersion ? (
        <section className="rounded border border-gray-200 bg-white p-5">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-sm font-semibold text-gray-800">
              Data quality - version {currentVersion}
            </h2>
            {quality ? <ScoreBadge score={quality.score} /> : null}
          </div>
          {versionQuery.isPending ? (
            <div className="mt-3">
              <LoadingState label="Loading quality report…" />
            </div>
          ) : versionQuery.isError ? (
            <div className="mt-3">
              <ErrorState
                message={versionQuery.error.message}
                onRetry={() => void versionQuery.refetch()}
              />
            </div>
          ) : quality ? (
            <>
              <p className="mt-1 text-xs text-gray-500">
                {quality.rows_valid} of {quality.rows_total} rows imported
                {quality.rows_rejected > 0 ? ` · ${quality.rows_rejected} rejected` : ""}.
              </p>
              <div className="mt-3">
                <QualityBars quality={quality} />
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-gray-200 text-gray-400 uppercase tracking-wide">
                      <th className="py-2 pr-4 font-medium">Column</th>
                      <th className="py-2 pr-4 font-medium">Type</th>
                      <th className="py-2 pr-4 font-medium">Filled</th>
                      <th className="py-2 pr-4 font-medium">Nulls</th>
                      <th className="py-2 pr-4 font-medium">Duplicates</th>
                      <th className="py-2 font-medium">Type errors</th>
                    </tr>
                  </thead>
                  <tbody>
                    {quality.columns.map((column) => (
                      <tr key={column.name} className="border-b border-gray-100">
                        <td className="py-2 pr-4 font-medium text-gray-800">{column.name}</td>
                        <td className="py-2 pr-4 text-gray-600">{column.type}</td>
                        <td className="py-2 pr-4 text-gray-600">{column.filled}</td>
                        <td className="py-2 pr-4 text-gray-600">{column.nulls}</td>
                        <td className="py-2 pr-4 text-gray-600">{column.duplicates}</td>
                        <td
                          className={`py-2 ${column.type_errors > 0 ? "text-danger-600" : "text-gray-600"}`}
                        >
                          {column.type_errors}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </section>
      ) : null}

      {hasVersion ? (
        <section className="rounded border border-gray-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-gray-800">Preview</h2>
          {previewQuery.isPending ? (
            <div className="mt-3">
              <LoadingState label="Loading preview…" />
            </div>
          ) : previewQuery.isError ? (
            <div className="mt-3">
              <ErrorState
                message={previewQuery.error.message}
                onRetry={() => void previewQuery.refetch()}
              />
            </div>
          ) : previewQuery.data ? (
            <>
              <p className="mt-1 text-xs text-gray-500">
                Showing {previewQuery.data.rows.length} of {previewQuery.data.total_rows} rows.
              </p>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-gray-200 text-gray-400 uppercase tracking-wide">
                      {previewQuery.data.columns.map((column) => (
                        <th key={column} className="py-2 pr-4 font-medium">
                          {column}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {previewQuery.data.rows.map((row, rowIndex) => (
                      <tr key={rowIndex} className="border-b border-gray-100">
                        {row.map((cell, cellIndex) => (
                          <td key={cellIndex} className="py-2 pr-4 text-gray-700">
                            {cell ?? <span className="text-gray-400">—</span>}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

/** Dataset list: upload form plus the registry table. */
function DatasetList({
  workspaceId,
  canWrite,
  onOpen,
  onUploaded,
}: {
  workspaceId: number;
  canWrite: boolean;
  onOpen: (datasetId: number) => void;
  onUploaded: (dataset: Dataset, record: DataImport) => void;
}) {
  const query = useQuery({
    queryKey: ["datasets", workspaceId],
    queryFn: () => fetchDatasets(workspaceId),
  });
  const kindsQuery = useDatasetKinds(workspaceId);

  return (
    <div className="space-y-6">
      {canWrite ? <UploadPanel workspaceId={workspaceId} onUploaded={onUploaded} /> : null}

      {query.isPending ? (
        <LoadingState label="Loading datasets…" />
      ) : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : query.data.length === 0 ? (
        <EmptyState
          title="No datasets yet"
          description="Import a CSV or Excel file above to create your first dataset. DUO will detect the columns, suggest a mapping and validate every row before anything is committed."
        />
      ) : (
        <section className="rounded border border-gray-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-gray-800">Datasets</h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-xs uppercase tracking-wide text-gray-400">
                  <th className="py-2 pr-4 font-medium">Dataset</th>
                  <th className="py-2 pr-4 font-medium">Kind</th>
                  <th className="py-2 pr-4 font-medium">Rows</th>
                  <th className="py-2 pr-4 font-medium">Version</th>
                  <th className="py-2 pr-4 font-medium">Quality</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((dataset) => (
                  <tr key={dataset.id} className="border-b border-gray-100">
                    <td className="py-2.5 pr-4">
                      <button
                        type="button"
                        onClick={() => onOpen(dataset.id)}
                        className="font-medium text-accent-600 hover:underline"
                      >
                        {dataset.name}
                      </button>
                      <p className="text-xs text-gray-500">{dataset.source_name}</p>
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-gray-600">
                      {kindLabel(kindsQuery.data, dataset.kind)}
                    </td>
                    <td className="py-2.5 pr-4 text-gray-600">{dataset.row_count}</td>
                    <td className="py-2.5 pr-4 text-gray-600">
                      {dataset.current_version > 0 ? `v${dataset.current_version}` : "—"}
                    </td>
                    <td className="py-2.5 pr-4">
                      <ScoreBadge score={dataset.score} />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={dataset.status} />
                    </td>
                    <td className="py-2.5 text-xs text-gray-500">
                      {formatDate(dataset.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

type View =
  | { name: "list" }
  | { name: "detail"; datasetId: number }
  | { name: "mapping"; dataset: Dataset; record: DataImport };

/** Data Studio: the import -> map -> validate -> version workflow. */
export function DataStudioPage() {
  const { current } = useWorkspaces();
  const [view, setView] = useState<View>({ name: "list" });

  if (!current) {
    return (
      <div>
        <PageHeader
          title="Data Studio"
          description="Import, validate, map and version the datasets that feed every DUO module."
        />
        <EmptyState
          title="No workspace selected"
          description="Create or select a workspace to manage its datasets."
        />
      </div>
    );
  }

  const canWrite = current.role !== "viewer";
  const canDelete = current.role === "owner" || current.role === "admin";

  function openMapping(dataset: Dataset, record: DataImport) {
    setView({ name: "mapping", dataset, record });
  }

  if (view.name === "mapping") {
    return (
      <MappingScreen
        key={view.record.id}
        workspaceId={current.id}
        dataset={view.dataset}
        record={view.record}
        onDone={(datasetId) => setView({ name: "detail", datasetId })}
        onCancel={() => setView({ name: "list" })}
      />
    );
  }

  if (view.name === "detail") {
    return (
      <DetailView
        key={view.datasetId}
        workspaceId={current.id}
        datasetId={view.datasetId}
        canWrite={canWrite}
        canDelete={canDelete}
        onBack={() => setView({ name: "list" })}
        onUploaded={openMapping}
      />
    );
  }

  return (
    <div>
      <PageHeader
        title="Data Studio"
        description="Import, validate, map and version the datasets that feed every DUO module."
      />
      <DatasetList
        key={current.id}
        workspaceId={current.id}
        canWrite={canWrite}
        onOpen={(datasetId) => setView({ name: "detail", datasetId })}
        onUploaded={openMapping}
      />
    </div>
  );
}
