# Phase 8 — Predictive Intelligence: forecasting, anomalies, churn, registry (complete)

**Objective:** the fifth real dashboard module, answering "what happens next, what looks
wrong, and who is about to leave?" — every model computed **locally** from stored rows
with its validation strategy on show. No dependencies added: stdlib statistics only
(ADR-022), recharts (already present).

## What was implemented

### Estimators (`backend/app/services/predictive.py`, ADR-022)

| Estimator | Method | Honest limits |
|-----------|--------|---------------|
| `fit_forecast` | Ordinary least-squares trend on period index with a **time-aware holdout**: the last 20 % of periods (min 2) never touch the fit; `mae`/`rmse`/`mape` are computed on that holdout only. Intervals are `1.96 · sigma` around the projection (sigma = holdout residual spread) | `InsufficientData` (→ 422) below 6 periods; `small_dataset: true` below 12 |
| `detect_anomalies` | Iglewicz–Hoaglin modified z-scores `0.6745 · (x − median) / MAD`, flagged above `ANOMALY_THRESHOLD = 3.5` | `MAD = 0`: equal points score `0.0`, a deviating point is flagged with `z = null` — never a fabricated number |
| `churn_risk` | Transparent weighted score `0.5·recency + 0.3·frequency + 0.2·cadence` (recency = days/90 capped, frequency = `1 − min(1, orders/5)`, cadence = mean gap/60, 0 for a single order); labels high ≥ 0.6, medium ≥ 0.35 | Components returned beside the score; `no_labels: true` in the run — no precision/recall invented |

### Endpoints (`backend/app/api/v1/predictive.py`)

| Endpoint | What it computes |
|----------|------------------|
| `GET /{ws}/forecast` | Fitted history + `horizon` projected periods with lower/upper bounds, holdout fit metrics, train/test row counts and a `limitations` object (small-dataset flag, forward-filled periods, metric unit, plain-language note). Metric defaults per business model (`mrr`/`revenue`); a wrong-model metric is 404 (ADR-013); under 6 periods is 422 |
| `GET /{ws}/anomalies` | Per-period value, modified z-score and flag, plus threshold / median / MAD and the anomaly count |
| `GET /{ws}/churn-risk` | Every buyer in the range: risk, label, the three components, order count, last order, net value and a CLV estimate `value + annualised·(1 − risk)` — B2C only (404 in B2B with an explanation), empty report rather than an error when there are no paid orders |
| `POST /{ws}/models/{key}/train` | Runs a local job (`revenue_forecast`, `metric_anomaly`, `customer_churn`), upserts `ModelRegistry`, appends a `ModelRun` (version + 1) with metrics, limitations, train/test rows and validation strategy, and persists the run's `Prediction` rows (201). Unknown job 422, unmodelled range 422, wrong-model metric 404, B2B churn 404; `data:write` required (403 for viewers) |
| `GET /{ws}/models`, `GET /{ws}/models/{key}` | Registry with full run history; detail adds the latest run's persisted predictions |

### Frontend (`features/predictive-intelligence/index.tsx`)

- **Forecast panel**: actual vs. dashed forecast chart, holdout MAE badge, train/holdout
  row counts, MAE/RMSE, and the limitations note rendered verbatim.
- **Anomalies panel**: flagged/median/MAD stats and a list of only the flagged periods
  with their z-scores.
- **Churn panel**: per-buyer table with risk badge, each component as a percentage,
  orders, value and CLV estimate, plus the heuristic note.
- **Model registry panel**: per-model cards showing algorithm, run count, latest-run
  metrics and validation strategy, with `Train …` buttons that POST and write the
  returned model into the query cache (so the new version appears immediately).

New `types/predictive.ts` + `services/predictive.ts`; Phase 8 fixtures/routes in
`tests/fixtures.ts` (query-stripped stubs, `POST …/train` stubbed by verb).

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_predictive_api.py` | 17 | OLS on a perfect line (zero holdout error, slope 10, 8/2 split), 5-point series refused, hand-math modified z-scores (median 20/MAD 5, spike z = 10.792, flat series → z 0), hand-math churn weights (0.7344 high / 0.1833 low with components), forecast endpoint (history, projection 110…150, zero-width interval, 422, model-scoped 404), anomaly endpoint (exactly one flagged period), churn endpoint (per-buyer CLV 207.72, B2B 404, empty report), training (version 1 → 2, persisted predictions, anomaly-only rows, churn `no_labels`, unknown job/small range/wrong metric/B2B refusals), auth matrix (viewer read 200 / train 403, outsider 404, anonymous 401) |
| `frontend/tests/predictiveIntelligence.test.tsx` | 5 | forecast with holdout error + limitations, flagged-anomaly list, churn components + CLV, train → new versioned run in the registry card, actionable 422 error state |
| totals | **239 backend, 65 frontend** | ruff, mypy (89 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

`navigation.test.tsx` now expects Product Management Studio (Phase 9) as the pending module.

## Deferred

- Real ML libraries (scikit-learn, XGBoost) — deliberately not installed; the registry,
  schemas and UI are designed so only the estimator bodies would change (ADR-022).
- Churn **outcome** tracking (did the customer actually leave?) — needs observation
  windows; until then the score stays a labelled heuristic with `no_labels: true`.
- B2B account-health prediction — B2C churn risk refuses in B2B workspaces rather than
  pretending the same formula applies.
