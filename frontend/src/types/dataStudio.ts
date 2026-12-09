/** Data Studio types (mirrors backend/app/schemas/data_studio.py). */

export type DatasetKind =
  | "customers"
  | "products"
  | "transactions"
  | "accounts"
  | "subscriptions"
  | "events"
  | "competitors"
  | "features"
  | "custom";

export type ImportStatus = "pending" | "processing" | "completed" | "failed";

export type SourceType = "csv" | "excel" | "sqlite" | "postgres" | "rest_api" | "events" | "manual";

export interface Dataset {
  id: number;
  name: string;
  kind: DatasetKind;
  source_type: SourceType;
  source_name: string;
  status: ImportStatus;
  row_count: number;
  current_version: number;
  notes: string;
  created_at: string;
  updated_at: string;
  /** Quality score of the current version; null until something is committed. */
  score: number | null;
}

export interface DatasetVersionSummary {
  id: number;
  version: number;
  row_count: number;
  checksum: string;
  notes: string;
  created_at: string;
  score: number | null;
}

export interface DatasetDetail extends Dataset {
  versions: DatasetVersionSummary[];
}

export interface ColumnProfile {
  name: string;
  inferred_type: string;
  nullable: boolean;
  null_count: number;
  distinct_count: number;
  sample_size: number;
  matched_ratio: number;
  sample_values: string[];
}

export interface ImportProfile {
  columns: ColumnProfile[];
  preview: (string | null)[][];
  total_rows: number;
  meta: Record<string, unknown>;
  suggested_mapping: Record<string, string>;
  sample_size: number;
}

export interface ImportIssue {
  row: number;
  column: string;
  issue: string;
  message: string;
  value?: string | null;
}

export interface DataImport {
  id: number;
  dataset_id: number | null;
  filename: string;
  source_type: SourceType;
  status: ImportStatus;
  rows_total: number;
  rows_valid: number;
  rows_rejected: number;
  mapping: Record<string, string>;
  issues: ImportIssue[];
  profile: ImportProfile;
  error_message: string;
  created_at: string;
  finished_at: string | null;
}

export interface DatasetCreateResult {
  dataset: Dataset;
  import_record: DataImport;
}

export interface QualityColumn {
  name: string;
  type: string;
  required: boolean;
  unique: boolean;
  nulls: number;
  filled: number;
  distinct: number | null;
  duplicates: number;
  type_errors: number;
  distinct_tracked_up_to: number | null;
}

export interface QualityReport {
  rows_total: number;
  rows_valid: number;
  rows_rejected: number;
  completeness: number;
  validity: number;
  uniqueness: number;
  consistency: number;
  score: number;
  has_identifier: boolean;
  weights: Record<string, number>;
  columns: QualityColumn[];
}

export interface CommitResult {
  status: ImportStatus;
  dry_run: boolean;
  rows_total: number;
  rows_valid: number;
  rows_rejected: number;
  issues: ImportIssue[];
  issue_count: number;
  quality: QualityReport | null;
  version: number | null;
  checksum: string;
  target_names: string[];
  message: string;
}

export interface VersionTargetColumn {
  source: string;
  name: string;
  type: string;
  required: boolean;
  unique: boolean;
}

export interface VersionDetail {
  id: number;
  dataset_id: number;
  version: number;
  row_count: number;
  columns: VersionTargetColumn[];
  quality: QualityReport;
  checksum: string;
  notes: string;
  created_at: string;
}

export interface DatasetPreview {
  columns: string[];
  rows: (string | null)[][];
  total_rows: number;
  version: number;
}

export interface FieldInfo {
  name: string;
  label: string;
  type: string;
  required: boolean;
}

export interface DatasetKindInfo {
  value: DatasetKind;
  label: string;
  fields: FieldInfo[];
}
