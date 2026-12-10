# Phase 5 — Customer Intelligence: RFM, cohorts, value, account health (complete)

**Objective:** the second real dashboard module, answering "who are our customers and how
do they behave?" from stored rows only. No dependencies added: plain SQL, stdlib
arithmetic, recharts (already present). Everything honours the global date range and the
model split (B2C buyers vs B2B accounts, wrong model → 404).

## What was implemented

### Endpoints (`backend/app/api/v1/customers.py`)

| Endpoint | Model | What it computes |
|----------|-------|------------------|
| `GET /{ws}/rfm` | B2C | Per-buyer recency (days from range end to last paid order), frequency (paid orders), monetary (`Σ total − tax`), each min–max normalised to a 1–5 score, plus the derived segment and the segment distribution (ADR-018) |
| `GET /{ws}/cohorts` | B2C | Monthly first-purchase cohorts (first paid order **ever** assigns the cohort; activity is restricted to the range), retention = active members ÷ cohort size per month offset |
| `GET /{ws}/customer-value` | B2C | Paying/new customers, orders, revenue, revenue-per-customer (the historical CLV proxy), orders-per-customer, repeat rate, mean lifespan days — and `cac: null` with an explicit note (ADR-019) |
| `GET /{ws}/account-health` | B2B | Per account: live MRR, seats, tenure, nearest renewal, and a health label `churned / trial / renewal_due / active` derived from stored status/dates (renewal ≤ 30 days past range end counts as due), plus flags (`on_hold`, `past_due`, `renewal_due`) |

RFM segment rules (first match wins): `champions` r≥4 & f≥4 & m≥4 → `loyal` r≥4 & f≥3 →
`new` r≥3 → `at_risk` f≥3 → else `hibernating`. Raw recency/frequency/monetary always
travel alongside the scores, so a label is never the only signal.

### Frontend (`features/customer-intelligence/index.tsx`)

- **B2C:** stat cards (paying customers, revenue/customer labelled *historical CLV*,
  repeat rate, orders/customer, avg lifespan, CAC shown as **"Not tracked"** with the
  reason as its hint), an RFM segment bar chart next to the scored-buyer table (recency,
  frequency, monetary, R F M, segment badge), and a cohort retention heatmap (indigo
  intensity = retention, title shows `active of size`).
- **B2B:** account health table with colour-coded health badges, MRR, seats, tenure and
  renewal date; the B2C sections are simply not rendered (never empty placeholders).

New `types/customers.ts` + `services/customers.ts` follow the existing fetcher patterns.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_customer_api.py` | 11 | hand-computed RFM (alice 170/2 orders → 555 champions, bob 80/1 → 111 hibernating), single-buyer midpoint scores (333), cohort decay (2 members → 50% at M1), customer value (250 revenue, 125/customer, 1.5 orders, 0.5 repeat, 1.0 d lifespan, `cac is None`), account health (active/churned/renewal_due/trial labels, live-MRR totals), 404 model matrix, 401/404 auth matrix |
| `frontend/tests/customerIntelligence.test.tsx` | 5 | value cards incl. honest CAC gap, RFM chart + buyer table, cohort heatmap, actionable error state, B2B health table with B2C sections absent |
| totals | **205 backend, 49 frontend** | ruff, mypy (78 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

`navigation.test.tsx` now expects Product Intelligence (Phase 6) as the pending module.

## Deferred

- Predictive CLV, churn probability and anomaly detection → Phase 8 (this phase is
  strictly historical).
- CAC needs marketing-spend import — the field exists (`cac: null`) and will fill in
  honestly once spend data exists.
- B2B expansion signals from `subscriptions.changes` (ADR-017 deferral) and contact-level
  engagement.
