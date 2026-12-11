# Phase 6 — Product Intelligence: engagement, funnels, adoption, retention (complete)

**Objective:** the third real dashboard module, answering "how do people actually use the
product?" from the event stream (`events`, `feature_events`) only. No dependencies added:
plain SQL over the existing tables, stdlib arithmetic, recharts (already present).
Everything honours the global date range; rates are `null` (never `0`) when their
denominator is empty.

## What was implemented

### Endpoints (`backend/app/api/v1/product.py`)

| Endpoint | Model | What it computes |
|----------|-------|------------------|
| `GET /{ws}/engagement` | B2C + B2B | Events, distinct active subjects, avg/peak DAU (zero days included), WAU/MAU (last 7/30 days ending at `to`), stickiness (avg DAU ÷ MAU), engagement rate (active ÷ total subjects), and signup activation (first event ever = `signup`, then any later event) |
| `GET /{ws}/funnel` | B2C + B2B | Ordered conversion funnel: a subject passes step *k* only after step *k−1* in time. Defaults per model (`page_view → add_to_cart → checkout → purchase` / `signup → login → feature_used`), overridable with `?steps=a,b,c` (2–8 distinct steps, else 422) |
| `GET /{ws}/feature-adoption` | B2B only | Per feature: distinct accounts using it in range, `Σ usage_count`, adoption = accounts ÷ non-prospect accounts; features with zero usage in range are still listed (as `0`), not hidden |
| `GET /{ws}/retention` | B2C + B2B | Weekly first-event cohorts (cohort = ISO week of the subject's **first event ever**; activity restricted to the range) with per-offset retention, plus session statistics (distinct sessions, events/session, sessions/subject) |

Subjects are keyed exactly like the schema's "one subject" rule: `c:<customer_id>`,
`a:<account_id>` or `r:<subject_ref>` — never both. Wrong model (`feature-adoption` in a
B2C workspace) is a 404, not an empty table.

### Frontend (`features/product-intelligence/index.tsx`)

- KPI strip: active users, engagement rate, stickiness, activation (with `9 of 12 signups`
  as the hint); `null` renders as `—` through `formatMetricValue`.
- Funnel: bar chart plus a drop-off table (users, from-previous-step %, overall %).
- Sessions panel: sessions, events/session, sessions/subject, avg/peak DAU, WAU/MAU.
- Feature adoption table (B2B): accounts, uses, adoption %, unused features included.
- Weekly retention heatmap reusing the extracted `components/common/CohortTable`
  (Phase 5's cohort table moved here so both modules render identically).

New `types/product.ts` + `services/product.ts`; Phase 6 fixtures live in
`tests/fixtures.ts` (query-string-stripped stubs).

### `category` dimension (ADR-020, deferred from Phase 3)

`units_sold` now accepts `breakdown=category` (B2C): the value lives on the order line,
so the split is exact and reconciles with the total. Order-level metrics (revenue,
orders, …) refuse the dimension with a 422 listing what they do support — no per-line
allocation is invented for money.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_product_api.py` | 9 | hand-computed engagement (9 events, 2 subjects, avg DAU 5/7 = 0.7143, stickiness 0.3571, activation 1/1), null-not-zero on an empty workspace, default B2C funnel (2 → 1 → 0 → 0 with `conversion: null` at 0÷0), custom steps + 422 validation, B2B default funnel, weekly retention (2026-W01/W02, both members retained) + session stats (4 sessions, 2.25 events/session), feature adoption (usage 6, accounts 2, unused feature at 0), B2B-only 404, 401/404 auth matrix |
| `backend/tests/test_analytics_api.py` | +1 | `category` breakdown reconciles (5 + 3 = 8 units) and revenue refuses it with the supported list |
| `frontend/tests/productIntelligence.test.tsx` | 5 | engagement/activation/stickiness cards, funnel chart + drop-off table, weekly retention heatmap + session stats, actionable error state, B2B feature adoption |
| totals | **215 backend, 54 frontend** | ruff, mypy, `alembic check`, tsc, eslint, prettier, vite build all clean |

`navigation.test.tsx` now expects Market Intelligence (Phase 7) as the pending module.

## Deferred

- A/B experiment analysis → Phase 9 (experiments ship with the experimentation module).
- Daily DAU *series* (per-bucket chart) — the endpoint reports avg/peak/WAU/MAU; a
  full event-time series joins the shared engine if a dashboard needs it.
- Contact/person-level B2B engagement (events attach to accounts today).
