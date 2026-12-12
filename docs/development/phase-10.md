# Phase 10 — Decision Intelligence: rule scans, recommendation lifecycle, outcomes (complete)

**Objective:** the seventh and final intelligence module, answering "what should we do
about it, and did it work?" — deterministic local rules turn stored rows into
evidence-backed recommendations, a reviewer walks them through
`detected → reviewed → accepted → implemented`, and outcomes are recorded afterwards to
measure whether the advice was useful. No paid LLM APIs, no model calls: every threshold
and every sentence of explanation is published code (ADR-024).

## What was implemented

### Rules service (`backend/app/services/rules.py`, ADR-024)

Four local rules over the workspace's default metric (B2C `revenue`, B2B `mrr`):

| Rule | Fires when | Priority band |
|------|------------|---------------|
| `revenue_decline` | growth vs the equal-length previous period ≤ **−10 %** | ≤ −25 % → `critical`, else `high` |
| `revenue_growth` | growth ≥ **+20 %** | ≥ +50 % → `high`, else `medium` |
| `metric_anomaly` | a bucket's modified z-score (ADR-022) > **3.5** | dip below the range median → `high`, spike → `medium` |
| `churn_risk` | ≥ 1 **B2C** buyer scores ≥ **0.6** on the recency/frequency/cadence heuristic | ≥ 3 at-risk buyers → `critical`, else `high` |

- **No comparable previous period** (empty or zero) → the trend rules stay silent:
  a fabricated 0 % change is worse than no finding (ADR-004).
- **Confidence** is a fixed, documented per-rule *evidence strength* (0.9 / 0.8 / 0.7 /
  0.75) — deterministic thresholds produce no statistical interval, so the number is
  never presented as a probability that the advice is right.
- **B2B skips `churn_risk`** (buyer churn is a B2C concept; account health covers
  subscription churn) and the scan response lists exactly which rules ran.
- **Idempotent scan**: a rule whose recommendation is still open
  (`detected/reviewed/accepted/implemented`) is counted as `skipped`, never duplicated;
  a `rejected` or `outcome_measured` rule may fire again with fresh evidence.

### Endpoints (`backend/app/api/v1/decisions.py`)

| Endpoint | What it does |
|----------|--------------|
| `POST /{ws}/decisions/scan?from&to` | Runs the rules (default: last 90 days), persists one recommendation per finding; returns created rows, skip count, rules evaluated and an idempotency note (**write: `data:write`**) |
| `GET /{ws}/decisions/recommendations?status&priority` | Newest-first list with workspace-wide status/priority tallies for the filter chips; unknown filter value → 422 |
| `GET /{ws}/decisions/summary` | Totals, per-status/per-priority counts, outcomes recorded, `usefulness_rate` (over **explicitly rated** outcomes only), `avg_metric_delta` (after − before where both exist) |
| `GET /{ws}/decisions/recommendations/{id}` | One recommendation with evidence, outcomes and the transitions currently allowed |
| `PATCH /{ws}/decisions/recommendations/{id}` | Lifecycle move; anything else → 422 listing what *is* allowed |
| `POST /{ws}/decisions/recommendations/{id}/outcomes` | Record an outcome and move to `outcome_measured` (**201**, `data:write`) |

**Lifecycle** (`TRANSITIONS`): `detected → reviewed → accepted → implemented`, with
`rejected` reachable from any pre-implementation state; `rejected` and
`outcome_measured` are terminal. `implemented → outcome_measured` is deliberately
**absent from PATCH**: that move happens exclusively by recording an outcome, so a
"measured" state can never be claimed without a measurement. Recording an outcome from
an earlier state → 422, and `metric_before`/`metric_after` must be given together
(422) so a delta can never be half a comparison.

**Honest outcome math**: `was_useful: null` stays `null` and is excluded from the
usefulness denominator (`usefulness_rate: null` when nothing is rated) — the summary
never counts silence as success.

### Schema

No migration: the phase reuses the `recommendations` / `recommendation_outcomes`
tables created in Phase 1 (migration `1ea1ac827f6b`). `alembic check` reports no new
operations; the migration chain is unchanged.

### Frontend (`features/decision-intelligence/index.tsx`)

- **Summary strip**: recommendations (with open/rejected/measured split), outcomes
  recorded with the rated tally, usefulness % (an honest "—" when nothing is rated) and
  average metric delta.
- **Rule scan**: "Run rule scan" POSTs the active date range and reports
  `created · skipped` plus the server's idempotency note.
- **Filters**: status and priority selects carrying the workspace-wide counts, so the
  chips can never contradict the list.
- **Recommendation cards**: problem statement, evidence line
  (`rule · metric · range`), every supporting metric with its reference and change,
  impact estimate, next action, `Evidence strength 0.9`, outcome chips
  (`Useful · delta +25` / `Not rated · no metric delta`), the allowed lifecycle buttons
  and an inline outcome form (usefulness, metric, before/after, notes) for
  `implemented`/`outcome_measured` rows.

New `types/decisions.ts` + `services/decisions.ts`; Phase 10 fixtures and routes in
`tests/fixtures.ts`.

**The pending-module pattern is retired**: `ModulePending` no longer renders anywhere —
all eight modules ship. `navigation.test.tsx` now asserts that Decision Intelligence
renders its real rule-scan page instead of a Phase 10 placeholder.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_decisions_api.py` | 15 | closed transition map + model-aware rules (unit), hand-computed decline (500 vs 1,000 → −50 % → critical, exact evidence facts), growth (+50 % → high, "Double down"), dead-band silence (+5 % → nothing), anomaly spike (median 100, MAD 1 → z = 269.8, medium), churn (1 of 2 buyers at 0.7344 → high, weights/at-risk value in evidence) and B2B rule set (no `churn_risk`, 0 created), priority bands (−15 % → high, +25 % → medium, 3 buyers → critical), idempotent scan (skip → reject → fires again), full lifecycle walk with outcome (`delta 15`, `resolved_at`), invalid transitions (exact 422 messages: allowed list, already, terminal, "recording an outcome"), outcome validation (422 before implementation, paired metrics, honest null rating), summary math (1 of 1 rated, avg delta 50, unrated excluded), list filters + 422s + workspace-wide counts, foreign/unknown ids → 404, auth matrix (viewer read 200 / write 403, outsider 404, anonymous 401) |
| `frontend/tests/decisionIntelligence.test.tsx` | 7 | summary strip + evidence round-trip (rule/range/metric/strength), unrated-vs-rated outcome labels, scan POST with the active range + note, allowed-transition buttons (implemented rows have none), outcome form POST with before/after, status filter query, honest empty state (`—`, never 0 %) |
| totals | **270 backend, 79 frontend** | ruff, mypy (97 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

## Deferred

- **Manual recommendation authoring** (create/edit a recommendation by hand) — the API
  model supports it; the UI ships the rules-first workflow.
- **Per-workspace threshold tuning** (change the −10 % / +20 % alerts per workspace) —
  thresholds are published constants today, which is what makes a scan reproducible.
- **Notifications/digests** for new findings — nothing sends mail in this build.
- **Rule provenance across re-scans** (link a re-fired rule to its previous
  recommendation) — rejected/measured findings start a fresh row by design.
