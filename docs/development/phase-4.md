# Phase 4 — Business Intelligence: P&L, contribution reports, CSV export (complete)

**Objective:** turn the Phase 3 engine into the first real dashboard module. Every number on
the page is produced by the shared analytics engine over the global date range, so a value
here is identical to the same metric in a series or a scorecard (ADR-013). No new
dependencies: SQL over the existing schema, Python's stdlib `csv` for exports, and the
already-installed recharts for charts.

## What was implemented

### Two new registry metrics

| Key | Kind | Definition |
|-----|------|------------|
| `cogs` | flow | `Σ cost_total` over paid orders — product cost of the period |
| `net_revenue` | derived | `revenue − refunds` — what was actually settled |

The registry now holds **21 metrics (13 B2C, 8 B2B)**. The registry↔dispatch set-equality
test keeps `registry.py` and `engine.py` locked together, and the derived-set assertion was
extended to `net_revenue`.

### Profit & loss / MRR waterfall — `GET /{ws}/pnl`

Model-aware at the API boundary:

- **B2C** is a statement built only from registered metrics, in statement order:
  `revenue → cogs → gross_margin → margin_rate → refunds → net_revenue`. Each row carries
  `value`, `previous` (equal-length previous period), `change` and `change_pct`, using the
  same `stats.change` / `stats.growth_rate` rules as scorecards (`null` growth from a zero
  base, `null` rates with no denominator).
- **B2B** is an MRR waterfall: `beginning_mrr → new_mrr − churned_mrr → ending_mrr → arr`.
  It reconciles **by construction**: every non-trial subscription contributes one
  `(started_on, ended_on, mrr_amount)` window and appears on exactly the rows it belongs to,
  so `beginning + new − churned = ending` holds for any range (ADR-017).

### Contribution reports

- `GET /{ws}/revenue-by-product` (B2C only): line-level `Σ line_total` per product for paid
  orders in the range, ranked with `share` of the total. 404 in a B2B workspace — the model
  has no products, so the endpoint does not exist for it (ADR-006/007 style: not an empty
  chart).
- `GET /{ws}/mrr-by-account` (B2B only): live subscriptions per account as of the range end,
  ranked by MRR with concentration shares.

### CSV export — `GET /{ws}/analytics/export` (ADR-016)

`report=scorecard | pnl | series`, plus `from/to/granularity/metric`. It reuses
`build_scorecard`, the P&L builders and `EvaluationContext.run`, so the file contains the
byte-identical numbers the UI shows, filtered by the exact active range/granularity/metric.
Response is `text/csv` with a `duo-<report>_<from>_<to>.csv` attachment header. Unknown
reports and missing `metric` for `series` are 422 with an actionable message; authorisation
matches the read endpoints (401 no token, 404 non-member).

Excel (`.xlsx`) export is deliberately **not** offered: it needs a third-party writer and
the requirement forbids new dependencies — CSV opens in every spreadsheet (ADR-016).

### Frontend — `features/business-intelligence/index.tsx`

Replaces the Phase 4 `ModulePending` placeholder with a real page: KPI strip (reused
`KeyMetrics`), revenue/MRR area chart, the P&L/waterfall table with previous-period columns,
a channel-or-segment bar chart (`breakdown` from the series endpoint), the product/account
contribution table, and two export buttons that download the CSV via a blob. Everything
reads the global `useDateRange`, and the B2B copy/endpoints swap automatically from
`workspace.business_model`. `api.text()` was added to the request helper for non-JSON
payloads.

### Bug fix found by the new tests

`WorkspaceProvider` wiped the persisted workspace selection (`duo.workspaceId`) during the
initial `authStatus === "loading"` pass, so a reload always fell back to the first
workspace. The boot effect now keeps the stored selection until auth resolves, and only
clears it for a genuinely anonymous session. The B2B test (which selects workspace 2 via
localStorage) is the regression guard.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_business_api.py` | 10 | hand-computed statement (revenue 250, cogs 70, margin 180, rate 0.72, refunds 50, net 200), waterfall reconciliation (0 + 800 − 300 = 500, ARR 6000), product/account ranking + shares, CSV headers/rows/filenames, 422/404/401 matrix |
| `frontend/tests/businessIntelligence.test.tsx` | 6 | B2C statement with comparisons, trend + breakdown charts, product shares, CSV export wiring, actionable error state, B2B waterfall/concentration with B2C-only affordances absent |
| totals | **194 backend, 44 frontend** | ruff, mypy (75 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

## Deferred

- Excel export (would need a writer dependency).
- Historical MRR from `subscriptions.changes` — the waterfall uses windows instead
  (ADR-017); revisit when upgrade/downgrade deltas matter.
- `category` dimension (line-level allocation) — still deferred to Phase 6 (ADR-014).
