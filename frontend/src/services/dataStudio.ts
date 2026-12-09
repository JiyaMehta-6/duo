import { api } from "./api";
import type {
  CommitResult,
  DataImport,
  Dataset,
  DatasetCreateResult,
  DatasetDetail,
  DatasetKind,
  DatasetKindInfo,
  DatasetPreview,
  VersionDetail,
} from "../types/dataStudio";

const base = (workspaceId: number) => `/api/v1/workspaces/${workspaceId}`;

/** Canonical fields of every dataset kind (drives the mapping dropdowns). */
export function fetchDatasetFields(workspaceId: number): Promise<DatasetKindInfo[]> {
  return api.get<DatasetKindInfo[]>(`${base(workspaceId)}/dataset-fields`);
}

export function fetchDatasets(workspaceId: number): Promise<Dataset[]> {
  return api.get<Dataset[]>(`${base(workspaceId)}/datasets`);
}

export function fetchDataset(workspaceId: number, datasetId: number): Promise<DatasetDetail> {
  return api.get<DatasetDetail>(`${base(workspaceId)}/datasets/${datasetId}`);
}

/** Upload a file as a brand-new dataset (multipart, not JSON). */
export function createDataset(
  workspaceId: number,
  file: File,
  name: string,
  kind: DatasetKind,
): Promise<DatasetCreateResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("name", name);
  form.append("kind", kind);
  return api.upload<DatasetCreateResult>(`${base(workspaceId)}/datasets`, form);
}

/** Upload another file for an existing dataset (creates the next version on commit). */
export function createImport(
  workspaceId: number,
  datasetId: number,
  file: File,
): Promise<DataImport> {
  const form = new FormData();
  form.append("file", file);
  return api.upload<DataImport>(`${base(workspaceId)}/datasets/${datasetId}/imports`, form);
}

export function deleteDataset(workspaceId: number, datasetId: number): Promise<void> {
  return api.delete<void>(`${base(workspaceId)}/datasets/${datasetId}`);
}

/**
 * Validate an import against a column mapping; `dryRun` reports what would
 * happen without writing a version.
 */
export function commitImport(
  workspaceId: number,
  importId: number,
  mapping: Record<string, string>,
  dryRun: boolean,
): Promise<CommitResult> {
  return api.post<CommitResult>(`${base(workspaceId)}/imports/${importId}/commit`, {
    mapping,
    dry_run: dryRun,
  });
}

export function fetchVersion(
  workspaceId: number,
  datasetId: number,
  version: number,
): Promise<VersionDetail> {
  return api.get<VersionDetail>(`${base(workspaceId)}/datasets/${datasetId}/versions/${version}`);
}

export function fetchPreview(
  workspaceId: number,
  datasetId: number,
  version?: number,
): Promise<DatasetPreview> {
  const query = version === undefined ? "" : `?version=${version}`;
  return api.get<DatasetPreview>(`${base(workspaceId)}/datasets/${datasetId}/preview${query}`);
}
