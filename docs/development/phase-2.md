# Phase 2 — Data Studio: ingestion, validation and versioned datasets (complete)

**Objective:** real file ingestion into DUO — upload a CSV/Excel file, profile it, map its
columns onto a dataset kind, validate every row, and commit an immutable, scored version
that later phases can analyse. No new dependencies: the parsers are standard library.

## What was implemented

### Parsers (`backend/app/services/parsing/`)

| Module | Responsibility |
|--------|----------------|
| `csv_parser.py` | Delimited text: encoding detection (`utf-8-sig`, falling back to `cp1252`), delimiter sniffing via `csv.Sniffer` with a deterministic consistency fallback (`, ; \t |`), header detection, row iteration |
| `xlsx_parser.py` | OOXML via `zipfile` + `xml.etree.iterparse`: workbook/sheet relationships, shared strings, inline strings, numeric/boolean/ISO-date cells, first-sheet default |
| `factory.py` | Extension → reader; `.xls` and unknown types rejected with an actionable message |
| `base.py` | `TableReader` protocol and `ParseError` |

Supported uploads: `.csv`, `.tsv`, `.tab`, `.txt`, `.xlsx`, `.xlsm`. Size limit
`DUO_MAX_UPLOAD_MB` (default 25 MB), row cap `DUO_MAX_IMPORT_ROWS` (default 100,000) —
both enforced with honest errors, never a truncated silent success.

### Profiling and inference

- `inference.py` — per-column type inference (`string` / `integer` / `number` / `date` /
  `datetime` / `boolean` / `email` / `url`), nullability, distinct counts (capped at
  20,000 to bound memory), sample values (first 1,000 rows), and `detect_date_format`
  which locks a column to a single date layout when the sample proves one (day-first when
  ambiguous — ADR-011).
- `fields.py` — the canonical field registry: for each `DatasetKind`
  (`customers`, `products`, `transactions`, `accounts`, `subscriptions`, `events`,
  `competitors`, `features`, `custom`) the list of target fields with label, type and
  whether they are required. This single source of truth feeds the API, the mapping
  screen and validation.
- `suggested_mapping` — header → target-field suggestions by exact and fuzzy match
  (`client_code` → `customer_id` etc.), so the mapping screen starts pre-filled rather
  than blank.

### Validation and quality (`quality.py`)

`validate_row` checks a projected row against its target columns: required values
present, types coercible, dates parseable, emails well-formed, identifiers unique within
the import. Every failure produces a structured issue
(`row`, `column`, `issue`, `message`, `value`); at most 200 issues are stored per import.

`QualityAccumulator.report()` returns a JSON-shaped dict with four metrics and one
headline score (ADR-012):

```
score = 0.25·completeness + 0.35·validity + 0.20·uniqueness + 0.20·consistency
```

plus a per-column table (filled, nulls, distinct, duplicates, type errors) that the UI
renders directly. The weights are part of the payload, never re-implemented client-side.

### Ingest pipeline (`ingest.py`)

1. **`save_upload`** — the request body is read at most `max_upload_bytes + 1` bytes
   (anything larger is a 413 before a single extra byte is kept), then stored under
   `DUO_IMPORTS_DIR/<workspace>/` with a random hex name so a hostile file name can never
   escape the directory; the original name lives on the import record.
2. **`profile_upload`** — parses the head of the file, builds the column profiles,
   preview rows and suggested mapping, and persists them on the `data_imports` row.
3. **`compile_targets`** — turns a mapping into typed target columns; rejects mappings
   that reference unknown source columns or unknown target fields (422 with the exact
   column named).
4. **`commit_import`** — validates every row, and on success writes a new
   `dataset_versions` row plus an immutable snapshot at
   `DUO_DATASETS_DIR/<dataset_id>/v<N>.csv` (header = target column names), updates the
   dataset's row count/current version/status, and records the quality report. The version
   checksum is the SHA-256 of that file. `dry_run` performs steps 1–3 and all validation
   but writes nothing.

Versions are immutable: committing again creates `v2` and never mutates `v1`, which is
what the version history and preview endpoints read from.

### API (`backend/app/api/v1/data_studio.py`)

All routes are workspace-scoped and use the existing dependency chain
(`ReadAccess` = `data:read`, write routes = `data:write`, delete = `workspace:write`);
cross-workspace access returns **404** (ADR-006).

| Method | Route | Purpose |
|--------|-------|---------|
| GET | `/api/v1/workspaces/{id}/dataset-fields` | Kinds + canonical fields (drives mapping dropdowns) |
| GET | `/api/v1/workspaces/{id}/datasets` | Registry with current version's score |
| POST | `/api/v1/workspaces/{id}/datasets` | Multipart upload → new dataset + staged import |
| GET | `/api/v1/workspaces/{id}/datasets/{ds}` | Detail with version history |
| DELETE | `/api/v1/workspaces/{id}/datasets/{ds}` | Delete dataset + stored snapshots |
| POST | `/api/v1/workspaces/{id}/datasets/{ds}/imports` | Stage another file for an existing dataset |
| GET | `/api/v1/workspaces/{id}/imports/{imp}` | Staged import with profile/mapping/issues |
| POST | `/api/v1/workspaces/{id}/imports/{imp}/commit` | `{mapping, dry_run}` → validation report or new version |
| GET | `/api/v1/workspaces/{id}/datasets/{ds}/versions/{v}` | Version columns + full quality report |
| GET | `/api/v1/workspaces/{id}/datasets/{ds}/preview` | First rows of a version (`?version=` optional) |

Audit events: `dataset.create`, `dataset.upload`, `dataset.commit`, `dataset.delete`.

### Schema and migration

Migration `871f213c5b30` adds the three Phase 2 columns —
`data_imports.profile_json`, `data_imports.storage_path`,
`dataset_versions.quality_json` (all `NOT NULL` with server defaults) — so profiling and
quality reports are stored, not recomputed. `alembic check` reports no pending changes.

### Frontend (`frontend/src/features/data-studio/`)

The `ModulePending` placeholder is gone. The page implements the full workflow:

- **Registry** — datasets with kind, rows, current version, status and a colour-coded
  quality badge (≥90% green, ≥70% amber, else red); upload panel (file + kind + name)
  visible only to `analyst` and above.
- **Mapping screen** — one row per detected source column (inferred type, nulls,
  distinct, samples) with a target-field select fed by `/dataset-fields`; the suggested
  mapping is pre-selected. Required-but-unmapped fields block the buttons with an
  explicit warning. **Validate only** runs the dry run; **Commit import** writes the
  version.
- **Result panel** — rows read/imported/rejected, the four quality bars, and the first
  problems with row/column/message, plus an "…and N more" line when issues are capped.
- **Dataset detail** — version history (rows, score, checksum prefix), the version's
  quality report (bars + per-column table), a data preview table, upload-a-new-version,
  and a two-step delete confirmation (owner/admin only).

`services/api.ts` learned one new trick: `FormData` bodies skip the JSON `Content-Type`
so the browser can set the multipart boundary (`api.upload`).

## Testing

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_parsing.py` | 27 | CSV sniffing/encoding/dialects, XLSX cell types, error paths |
| `backend/tests/test_inference.py` | 36 | Type inference, date-format locking, coercion |
| `backend/tests/test_quality.py` | 24 | Row validation, weighted score, per-column report |
| `backend/tests/test_data_studio_api.py` | 15 | Full upload→map→commit flow, dry run, versions, preview, RBAC (viewer read-only, analyst write), cross-workspace 404, audit events, `dataset-fields` metadata |
| `frontend/tests/dataStudio.test.tsx` | 10 | Registry, empty state, viewer read-only, upload→mapping, dry run, commit→detail, required-field blocking, backend error surfacing, delete confirmation |

`tests/xlsx_builder.py` builds real OOXML workbooks with `zipfile` — the Excel tests run
against genuine `.xlsx` bytes, not a mock.

Backend: `pytest` green (139 tests), `ruff` clean, `mypy` clean (62 files).
Frontend: `tsc`, `eslint`, `prettier` clean, `vitest` 31 tests green, `vite build` OK.

## Known gaps / next phase

- Version snapshots are CSV (readable, dependency-free, diff-able); a columnar format
  (Parquet) is a later optimisation and would need a dependency decision (ADR-010's bar).
- No scheduled or API-based sources yet — `source_type` already reserves
  `sqlite`/`postgres`/`rest_api`/`events`/`manual` for later phases.
- Duplicate detection within a file is exact-match only (no fuzzy matching).
