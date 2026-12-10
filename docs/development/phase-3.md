# Phase 3 — Shared analytics engine: metric registry, series, scorecards (complete)

**Objective:** one analytics engine every later module reuses — a metric is defined once,
computed once and rendered from the same numbers whether it appears as a time series, a
scorecard cell or (from Phase 4 on) a dashboard panel. No new dependencies: SQL over the
existing schema plus pure Python statistics.

## What was implemented

### Statistics (`backend/app/services/analytics/stats.py`)

Pure functions reused by every later phase (forecasting, anomaly detection, dashboards):
`percentile` (linear interpolation, clamped), `describe` → `count/min/max/mean/median/p90/
stddev` (nulls instead of errors on empty input, `stddev = null` for a single value),
`change` (absolute difference), `growth_rate` (relative to the previous value, `null` when
the previous value is zero — never `Infinity`) and `moving_average` (trailing window, ramp
periods stay `null`, windows containing a gap stay `null` rather than silently backfilled).

### Buckets (`backend/app/services/analytics/buckets.py`)

Calendar arithmetic behind every series: inclusive ranges `[from, to]`, half-open buckets
(`start` inclusive, `end` exclusive), labels `YYYY-MM-DD` / `2026-W02` (ISO weeks, Monday
start) / `YYYY-MM`. Series are always built from a complete bucket list, so periods with
no data appear as explicit zeros instead of vanishing. Guard rails: `MAX_RANGE_DAYS = 1830`
(5 years) and `MAX_POINTS = 400`, both enforced with a 422 and an actionable message
*before* any query runs. `previous_range` returns the equal-length period immediately
before; `default_range` is the last 90 days.

### Metric registry (`backend/app/services/analytics/registry.py`) — ADR-013

`MetricDefinition(key, label, description, formula, unit, category, kind, models,
breakdowns)` is the **single source of truth** for a KPI. 19 metrics ship in Phase 3:

| Model | Metrics |
|-------|---------|
| B2C (11) | `revenue`, `orders`, `aov`, `gross_margin`, `margin_rate`, `refunds`, `refund_rate`, `units_sold`, `active_customers`, `new_customers`, `customers_total` |
| B2B (8) | `mrr`, `arr`, `active_subscriptions`, `seats`, `new_accounts`, `churned_accounts`, `net_new_accounts`, `churn_rate` |

`DIMENSIONS` maps each breakdown dimension to the models whose tables actually have the
column (`channel`/`country`/`acquisition` for B2C, `segment`/`country`/`plan` for B2B), and
`DEFAULT_SCORECARD` picks each model's Overview KPI strip. The API serves this metadata;
the UI formats by `unit` and never hard-codes a KPI list.

### Engine (`backend/app/services/analytics/engine.py`) — ADR-014

`EvaluationContext` memoises every `(metric, dimension)` pair for one range, so a
scorecard of four metrics never runs the same query twice. Three computation kinds:

- **flow** — SQL `SUM`/`COUNT` grouped by `func.date()` (UTC day), folded to week/month
  buckets in Python; zero-filled per bucket; range total from the same filters.
- **stock** — rows fetched once and evaluated in Python *as of each bucket end*
  (`MRR` = live subscriptions' stored `mrr_amount`; `customers_total` = accounts acquired
  by that date), range total as of the range end.
- **derived** — composed from other metrics through the memoised `ctx.run(...)`:
  `aov = revenue ÷ orders`, `margin_rate`, `refund_rate`, `net_new = new − churned`,
  `arr = mrr × 12`, `churn_rate = churned ÷ accounts at risk *during* the bucket`.

Distinct metrics (`active_customers`) stream `(day, entity)` pairs and union them into
Python sets — a customer ordering twice in a week is counted once per bucket and once for
the range. Breakdowns run alongside the series in a second grouped query and are sorted
largest-first; `None` (an undefined ratio, e.g. `aov` with no orders) sinks to the bottom
and is returned as JSON `null`, never `0`.

Churn rate's denominator is the **at-risk population** (accounts live at any point inside
the bucket), taken from the same rows as the numerator, so the rate can never exceed 100%.

### API (`backend/app/api/v1/analytics.py`)

| Method | Route | Purpose |
|--------|-------|---------|
| GET | `/api/v1/workspaces/{id}/metrics` | Catalog: metrics for this workspace's business model + available dimensions |
| GET | `/api/v1/workspaces/{id}/metrics/{key}/series` | `?from&to&granularity&breakdown&compare&moving_average` → zero-filled points, total, stats, previous-period comparison, breakdown, moving average |
| GET | `/api/v1/workspaces/{id}/scorecard` | `?from&to&keys` → several metrics' totals vs the previous equal-length period (defaults to the model's scorecard) |

Every route requires only `data:read` (viewers included); reads never mutate. Validation
is honest and specific: unknown metric **404**, metric of the other business model **404**
(`mrr` in a B2C workspace), cross-workspace **404** (ADR-006), unauthenticated **401**,
inverted/over-long ranges, unknown or unsupported breakdowns, oversized point counts and
too-long moving-average windows **422** with a message naming the valid alternatives.
Rounding happens at the boundary by unit: currency 2 dp, ratio 4 dp, counts whole.

No migration was needed — Phase 3 reads the Phase 1 schema.

### Frontend

- `types/analytics.ts` + `services/analytics.ts` — wire types mirroring the schemas and
  typed fetchers building the query strings.
- **Global date range** (Phase 3 promise): `DateRangeProvider` holds one range for the
  whole app (presets 30 days / 90 days / 12 months / custom ISO inputs, persisted in
  `localStorage`, defaults to the backend's 90-day window, inverted custom input rejected
  at the source). `DateRangeSelector` in the top bar replaces the old placeholder; every
  analytics query reads `useDateRange()`, so one change re-fetches them all.
- **Overview "Key metrics"** (`features/overview/KeyMetrics.tsx`): the workspace's
  default scorecard over the global range — model-aware with no client-side branching
  (the backend picks the KPIs), unit-aware formatting (grouped currency, percent ratios,
  whole counts), `—` for `null`, and a neutral ▲/▼ delta versus the previous period
  (direction is shown, not judged — "up" is not universally good for a churn metric).
  Loading, error-with-retry and "no workspace" states are honest: without a workspace
  the section is absent, not a row of zeros.

`tests/fixtures.ts` now strips query strings before matching routes (analytics calls all
carry `?from=…&to=…`) and ships a default scorecard stub for the authenticated routes.

## Testing

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_analytics_stats.py` | 15 | Percentiles, describe edge cases, growth from zero, moving-average gaps |
| `backend/tests/test_analytics_registry.py` | 8 | Registry ↔ engine set equality, model scoping, breakdown validity, scorecard defaults |
| `backend/tests/test_analytics_api.py` | 22 | Hand-computed revenue/orders/AOV/margin/refund numbers, week/month folding, breakdowns, comparison, moving average, B2B MRR/ARR/churn, empty-workspace zeros, 401/404/422 matrix, viewer access |
| `frontend/tests/analytics.test.tsx` | 7 | Range default + preset change re-fetch, custom inputs, scorecard rendering/formatting, per-workspace request, backend error surfacing, no-workspace absence, formatter units |

Every API expectation is arithmetic done by hand from the seeded rows (e.g. revenue
`110 + 80 + 60 = 250`, `aov = 250/3 = 83.33`, `refund_rate = 50/300 = 0.1667`,
`churn_rate = 1 ÷ 2 at risk = 0.5`), so a regression in filtering, bucketing, joining or
rounding fails with an exact number.

Backend: `pytest` green (184 tests), `ruff` clean, `mypy` clean (72 files),
`alembic check` clean (no schema change).
Frontend: `tsc`, `eslint`, `prettier` clean, `vitest` 38 tests green, `vite build` OK
(489 kB).

## Known gaps / next phase

- Historical MRR changes (`subscriptions.changes`) are not replayed yet: MRR is the stored
  `mrr_amount` of currently-live subscriptions evaluated as-of each bucket. Back-dated
  expansion/contraction history arrives with the revenue analytics of Phase 4.
- The `category` product dimension is intentionally absent (order-vs-line allocation is
  ambiguous); it needs an allocation decision before Phase 6.
- Series are returned as JSON points (max 400); no streaming/caching layer yet — fine at
  this scale, revisit in Phase 11 (performance).
- The Overview shows the scorecard only; per-metric charts arrive with the Phase 4
  dashboards, reusing `fetchMetricSeries` unchanged.
