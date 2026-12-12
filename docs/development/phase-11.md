# Phase 11 — Integration, performance, global filters, full test pass (complete)

**Objective:** harden the platform now that all eight modules ship — remove the
N+1 query patterns hiding in list endpoints, prove the phases actually connect
end to end, prove the global date range really is global, and run the whole
test pass green (ADR-025).

## What was implemented

### Performance: constant query counts at any row count (ADR-025)

Four list endpoints loaded their children lazily, issuing one query per row:

| Endpoint | Per-row load | Fix |
|----------|--------------|-----|
| `GET /{ws}/backlog` | `feature_request.user_stories` + evidence lookups | `selectinload(user_stories)` + one shared `EvidenceCache` (3 bulk queries) built only when a `decision`/`market` ref needs it |
| `GET /{ws}/decisions/recommendations` | `recommendation.outcomes` | `selectinload(outcomes)` |
| `GET /{ws}/models` | `model_registry.runs` | `selectinload(runs)` |
| `GET /{ws}/experiments` | `experiment.results` | `selectinload(results)` |

Evidence resolution in `_evidence` now reads from an `EvidenceCache` TypedDict
(recommendation titles, tracked feature keys, rival-shipped feature keys) built
once per list; single-item paths build the same cache lazily, so behaviour and
labels are byte-for-byte identical to before (the studio tests still assert the
exact labels).

**Query-budget tests** (`backend/tests/test_performance.py`) attach a
`before_cursor_execute` listener, count the SQL statements one GET executes,
then grow the table tenfold and count again. The contract is **equality** — a
rising count is an N+1 regression — plus a generous absolute budget of 12
statements for auth + workspace resolution + counts.

### Integration: one workspace's rows flow through every layer

`backend/tests/test_integration.py`:

- **The chain**: seeded orders → shared analytics engine (series, scorecard,
  registry) → rule scan produces `revenue_decline` (-50 %) → a backlog item links
  to it as `source=decision` evidence and **resolves** to the recommendation's
  title (Phase 9 ↔ Phase 10 interop) with a hand-checked RICE score →
  `detected → reviewed → accepted → implemented` → outcome recorded
  (`delta 250`) → summary reports `usefulness_rate 1.0` and
  `avg_metric_delta 250` → a re-scan of a *measured* rule fires once more
  (ADR-024: only **open** rules are skipped).
- **Isolation**: workspace B gets 404 (never 403) on A's recommendation, and a
  backlog item in B pointing at A's id resolves `false` — evidence never leaks
  across workspaces.

### Global filters

The top-bar range was already wired through `useDateRange` in every module;
`frontend/tests/globalFilters.test.tsx` now proves it end to end: the default
90-day window reaches the Overview **and** Business Intelligence, one change of
the selector re-requests the open module with `from=…30d`, Customer
Intelligence then opens with the *same* range, and no request after the change
still carries the stale 90-day window.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_performance.py` | 4 | scale-independent query counts for recommendations, backlog (stories + resolved decision evidence), models and experiments; absolute budget ≤ 12 statements; payload correctness at 50 rows |
| `backend/tests/test_integration.py` | 2 | full orders → analytics → decisions → studio → outcome chain with hand-computed numbers (−50 %, RICE 266.6667, delta 250); cross-workspace 404 + unresolved evidence |
| `frontend/tests/globalFilters.test.tsx` | 1 | range propagates across Overview → BI → Customer, refetch on preset change, no stale window |
| totals | **276 backend, 80 frontend** | ruff, mypy (99 files), `alembic check` (no new operations), tsc, eslint, prettier all clean |

## Deferred

- **Streaming/caching for series** (the Phase 3 note): responses are still JSON
  capped at 400 points; fine at this scale, revisit with real traffic data.
- **PostgreSQL performance verification** — the query-count contract holds on
  SQLite in CI; PostgreSQL has not been exercised (documented limitation).
- **Payload-size budgets** — this phase counts statements, not bytes; large
  breakdowns still ship as one JSON body.
