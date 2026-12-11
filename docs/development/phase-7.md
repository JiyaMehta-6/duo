# Phase 7 — Market Intelligence: competitors, gaps, local sentiment (complete)

**Objective:** the fourth real dashboard module, answering "how do we compare, and where
are we losing?" from stored competitor rows plus reviews analysed **on-prem**. No
dependencies added: plain SQL, a stdlib lexicon scorer, recharts (already present).
Market data is not model-scoped — both B2B and B2C workspaces track competitors.

## What was implemented

### Local sentiment engine (`backend/app/services/sentiment.py`, ADR-021)

Dependency-free lexicon + rule scorer: lowercase `[a-z']+` tokens, sentiment words at
±1 scaled by a two-token window (intensifier ×1.5, diminisher ×0.5, negator flips),
`score = Σ contribution ÷ Σ |modifier|` clamped to `[-1, 1]`, labels at `±0.1`, and
keyword themes (`pricing`, `onboarding`, `performance`, `support`, `usability`,
`features`, `reliability`). Deterministic, testable, and nothing leaves the machine.

### Endpoints (`backend/app/api/v1/market.py`)

| Endpoint | What it computes |
|----------|------------------|
| `GET /{ws}/competitors` | Competitor profiles with products, the JSON feature matrix, the **latest** price point per product (newest `recorded_at` wins), per-product review count/mean sentiment, plus a `totals` tally of rows by `evidence_source` so imported evidence is never blurred with manual guesses |
| `GET /{ws}/feature-gaps` | Features competitors ship that we do not (no feature row, or a stage outside `released/live/shipped/ga`): `competitor_share` (distinct competitors offering it), `demand` (share of reviews mentioning the key — `null` when there are no reviews), `opportunity = 0.6·coverage + 0.4·demand`, ranked |
| `GET /{ws}/sentiment` | Range-filtered aggregate: mean score, positive/neutral/negative counts, theme counts with shares, per-product means, and the most recent reviews (`limit`), optional `?product_id=` |
| `POST /{ws}/reviews` | Analyses the text with the local scorer and stores score, label and themes (201); a product from another workspace is 404, blank text is 422, `data:write` required (403 for viewers) |

### Frontend (`features/market-intelligence/index.tsx`)

- **Evidence strip**: row counts per `evidence_source` (import / public data / manual)
  with colour-coded badges repeated on every competitor, product and price.
- **Competitors panel**: positioning, website, products with the feature matrix chips
  (present vs. struck-through), latest price, review count and mean sentiment.
- **Feature gaps table**: coverage %, demand %, our stage (`missing` when absent) and
  the opportunity score.
- **Sentiment panel**: stat cards (reviews, avg score, label counts), theme bars,
  recent reviews with score/label/themes, and an "Analyse a review" form that POSTs to
  the local scorer and refreshes the report.

New `types/market.ts` + `services/market.ts`; Phase 7 fixtures live in `tests/fixtures.ts`
(query-stripped stubs, `POST /reviews` stubbed by verb).

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_market_api.py` | 7 | scorer unit rules (positive/negative/negation/intensifier/neutral/mixed/themes), competitor matrix with latest-price-wins and evidence tally, empty workspace, hand-scored gaps (coverage 1.0/0.5 → 0.6/0.3, demand null without reviews), sentiment aggregates (avg 0.0, 1/1/1 labels, themes 2/3 & 1/3, per-product means), POST analysis + 404/422, 401/404/403 auth matrix |
| `frontend/tests/marketIntelligence.test.tsx` | 6 | evidence separation, pricing/feature matrix, gap scoring, sentiment report + themes, local review analysis flow, actionable error state |
| totals | **222 backend, 60 frontend** | ruff, mypy (85 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

`navigation.test.tsx` now expects Predictive Intelligence (Phase 8) as the pending module.

## Deferred

- Price **history** charts (every `CompetitorPrice` row is kept; the API returns the
  latest only) — add with a time-series view when a dashboard needs it.
- Imported review ingestion as a Data Studio dataset kind — the canonical fields exist;
  reviews are posted through the API for now.
- Sentiment beyond the lexicon (aspect-based scoring) — deliberately not faked; the
  current scorer says exactly what it measures.
