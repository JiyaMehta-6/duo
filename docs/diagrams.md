# Architecture diagrams

The [README](../README.md#architecture) carries the full component diagram.
This page adds the three flows that are harder to see from a static layer
picture. All diagrams are Mermaid and render on GitHub.

## 1. Request lifecycle

Every API request takes the same guarded path: authenticate → resolve the
workspace → enforce RBAC → handler → service/registry → SQLite.

```mermaid
sequenceDiagram
    participant B as Browser (React)
    participant P as Vite proxy (/api)
    participant A as FastAPI router
    participant G as require_permission
    participant S as Service / registry
    participant D as SQLite

    B->>P: GET /api/v1/workspaces/1/metrics/revenue/series?from&to
    P->>A: forwarded (same origin in dev)
    A->>G: dependency: decode JWT, load membership
    G->>G: role >= required (owner/admin/analyst/viewer)
    G-->>A: WorkspaceContext
    A->>S: evaluate(metric_key, range, granularity)
    S->>D: one parameterised query
    D-->>S: rows
    S-->>A: bucketed points + comparison
    A-->>B: SeriesOut (max 400 points, ADR-015)
```

Failures are deliberate: **401** no/expired token, **403** authenticated but
role lacks `data:read`/`data:write`, **404** the workspace (or child row) is
not visible to this user — cross-workspace ids are never confirmed (ADR-006).

## 2. Data flow: one source row, every module

Imported or seeded rows are written once; every KPI in the product is derived
from them by the shared analytics engine.

```mermaid
flowchart LR
    CSV[CSV / Excel upload] --> DS[Data Studio<br/>parse → validate → quality score<br/>immutable versions]
    SYN[Synthetic seed<br/>make seed] --> DB[(SQLite)]
    DS --> DB
    DB --> REG[Metric registry<br/>21 metrics: 13 B2C / 8 B2B<br/>ADR-013]
    REG --> BI[Business Intelligence<br/>P&L / MRR waterfall]
    REG --> CI[Customer Intelligence<br/>RFM / CLV / cohorts]
    REG --> PI[Product Intelligence<br/>funnels / adoption]
    REG --> PRED[Predictive Intelligence<br/>forecast / anomalies / churn]
    DB --> MKT[Market Intelligence<br/>competitors / local sentiment]
    DB --> ST[Product Management Studio<br/>RICE / roadmap / releases]
    DB --> DEC[Decision Intelligence<br/>4 local rules → recommendations]
    DEC -.evidence ref.-> ST
    ST -.measured outcome.-> DEC
```

Quality scores, forecasts and recommendations all read the same tables, so a
number shown in one module can always be traced back to the rows that produced
it (integration-tested in `backend/tests/test_integration.py`).

## 3. Recommendation lifecycle

Server-enforced transitions; the only path to `outcome_measured` is recording
an actual outcome (ADR-024).

```mermaid
stateDiagram-v2
    [*] --> detected: rule scan creates it
    detected --> reviewed: reviewer accepts the finding
    detected --> rejected: reviewer dismisses
    reviewed --> accepted: worth doing
    reviewed --> rejected: dismissed
    accepted --> implemented: shipped
    accepted --> rejected: dropped
    implemented --> outcome_measured: POST /outcomes (only path)
    rejected --> [*]: terminal
    outcome_measured --> [*]: terminal

    note right of implemented
      PATCH cannot move implemented →
      outcome_measured: a "measured"
      state requires a measurement
    end note
```

`resolved_at` is stamped on `rejected` and `outcome_measured`. A rule whose
recommendation is still open (`detected/reviewed/accepted/implemented`) is
**skipped** on the next scan — never duplicated; a terminal one may re-fire
with fresh evidence.
