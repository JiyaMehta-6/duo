# DUO

> **Two markets. One intelligence.**
>
> Unified Business, Product & Decision Intelligence Platform for B2B and B2C companies.

[![CI](https://github.com/JiyaMehta-6/duo/actions/workflows/ci.yml/badge.svg)](https://github.com/JiyaMehta-6/duo/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## What is DUO?

DUO is one integrated platform for understanding, analysing, predicting and improving business
performance across two business models:

- **B2C** — D2C brands, e-commerce, retail, consumer apps and consumer subscriptions.
- **B2B** — SaaS, enterprise software, agencies, service providers and subscription businesses.

Both models run in separate, configurable **workspaces** that share one analytics and
intelligence engine, so a customer's purchase history can feed RFM segmentation, revenue
reporting, CLV prediction and retention recommendations **without being calculated twice**.

### The eight modules

| # | Module | Purpose | Status |
|---|--------|---------|--------|
| 01 | Business Intelligence | Revenue, margins, P&L, KPI scorecards | ✅ Phase 4 |
| 02 | Customer Intelligence | RFM, CLV, retention, cohorts, churn | ✅ Phase 5 |
| 03 | Product Intelligence | Events, funnels, engagement, adoption | ✅ Phase 6 |
| 04 | Market Intelligence | Competitors, pricing, local sentiment | ✅ Phase 7 |
| 05 | Predictive Intelligence | Forecasting, churn, anomaly ML models | ✅ Phase 8 |
| 06 | Product Management | Roadmap, backlog, RICE scoring | ✅ Phase 9 |
| 07 | Decision Intelligence | Evidence-backed recommendations | ✅ Phase 10 |
| 08 | Data Studio | Import, validate, map, version datasets | ✅ Phase 2 |

**Current status: Phase 12 (GitHub release: contribution guide, flow diagrams,
screenshots of the live app) complete — all 12 roadmap phases delivered.**
Phase 1 delivered the full 33-table schema, JWT authentication with bcrypt password hashing,
B2B/B2C workspace isolation with four-level RBAC, audit logging, and a deterministic synthetic
dataset (≈70k rows + sample CSVs) reproducible with `make seed`. Phase 2 adds real CSV/Excel
ingestion built **entirely on the Python standard library**: column profiling, suggested
mapping, row-by-row validation with a weighted quality score, immutable dataset versions with
preview and history. Phase 3 adds the shared analytics engine: registered metrics,
calendar-bucketed time series with comparisons and breakdowns, scorecards, statistics, and
the global date-range selector on the Overview. Phase 4 turns that engine into the Business
Intelligence module: a model-aware profit & loss statement (B2C) or reconciling MRR waterfall
(B2B), revenue/MRR trend charts, channel-or-segment breakdowns, product and account
contribution tables, and CSV export of any report reflecting the active filters — 21
registered metrics in total (13 B2C, 8 B2B). Phase 5 adds Customer Intelligence: RFM
scores with segment distribution, monthly cohort retention heatmaps, historical customer
value (with an honest "CAC not tracked" gap) and B2B account health with renewal and churn
labels. Phase 6 adds Product Intelligence from the event stream: DAU/WAU/MAU, stickiness
and signup activation, ordered conversion funnels with drop-off, B2B feature adoption, and
weekly first-event retention cohorts with session statistics. Phase 7 adds Market
Intelligence: competitor profiles with pricing and feature matrices (every row labelled
by evidence source), scored feature gaps, and review sentiment analysed **locally** by a
deterministic lexicon — no external API, ever. Phase 8 adds Predictive Intelligence from
the same stored rows: an OLS trend forecast validated on a time-aware holdout,
Iglewicz–Hoaglin modified z-score anomaly flags, a transparent weighted churn-risk score
with every component exposed, and a model registry that versions each training run with
its metrics, limitations and persisted predictions — no external API, no ML download,
every number reporting its own limits (ADR-022). Phase 9 adds the Product Management
Studio: an evidence-linked feature backlog with user stories and acceptance criteria,
RICE scores recomputed server-side on every write, a median-split impact/effort matrix,
dated roadmap milestones, post-release usage measured from real feature events, and A/B
lift/p-values from a local two-proportion z-test (ADR-023). Phase 10 adds Decision
Intelligence: four published local rules (revenue trend, bucket anomalies, buyer churn
risk, growth opportunities) turn stored rows into evidence-backed recommendations with a
server-enforced lifecycle, idempotent scans that never duplicate advice, and outcome
records whose usefulness statistics only count explicitly rated results (ADR-024). Every
module now ships — no pending placeholders, no fake charts, no hardcoded metrics.
Phase 11 hardens the whole: list endpoints eager-load their children so query counts
stay constant at any row count (tested budgets, ADR-025), an end-to-end test walks
orders → analytics → decisions → studio → outcome, and the global date range is
proven to follow the user across every module.

---

## Architecture

```mermaid
flowchart TB
    subgraph A["Layer A - User interface (React + TypeScript + Vite)"]
        UI[Navigation · Dashboards · Workspaces · Charts · Reports]
    end
    subgraph B["Layer B - Application & intelligence services (FastAPI)"]
        API[REST API /api/v1]
        AN[Shared analytics engine<br/>metric registry · aggregations · cohorts]
        ML[ML pipelines<br/>forecasting · churn · CLV · anomalies]
        DEC[Decision engine<br/>rules · evidence · recommendations]
    end
    subgraph C["Layer C - Data infrastructure"]
        ING[Ingestion & validation]
        DB[(SQLite / PostgreSQL)]
        VER[Dataset versions · model registry · audit logs]
    end
    UI --> API
    API --> AN
    API --> ML
    API --> DEC
    AN --> DB
    ML --> DB
    DEC --> DB
    ING --> DB
    UI -. imports .-> ING
```

Every analytical module reads through the **same metric registry and data layer** — one
formula per KPI, defined in `backend/app/services/analytics/registry.py`, served by the
metrics API and summarised in `docs/development/phase-3.md` (ADR-013). Step-by-step
flows (request lifecycle, data flow, recommendation lifecycle) are drawn in
[`docs/diagrams.md`](docs/diagrams.md).

---

## Technology stack

| Layer | Choices | Cost |
|-------|---------|------|
| Frontend | React 19, TypeScript 5.9, Vite 8, Tailwind CSS 4, TanStack Query, React Router 7, Recharts, Zod | Free / OSS |
| Backend | Python 3.14, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, Uvicorn | Free / OSS |
| Database | SQLite (default), PostgreSQL (optional deployment) | Free / OSS |
| ML | Dependency-free local estimators (OLS trend, modified z-scores, weighted risk, ADR-022); scikit-learn / XGBoost reserved | Free / OSS |
| Tooling | uv, npm, pytest, Vitest, Ruff, mypy, ESLint, Prettier, GitHub Actions | Free / OSS |

**No paid APIs, no API keys, no subscriptions, no billing accounts are required at any point.**

---

## Quick start

### Prerequisites

- Python **≥ 3.14** and [uv](https://docs.astral.sh/uv/)
- Node.js **≥ 26** (or any actively supported LTS) and npm

### 1. Install

```bash
git clone https://github.com/JiyaMehta-6/duo.git
cd duo

uv sync                 # backend deps into the single root .venv
cd frontend && npm install && cd ..
```

### 2. Configure (optional)

```bash
cp .env.example .env    # sensible development defaults are built in
```

### 3. Migrate the database

```bash
uv run alembic -c backend/alembic.ini upgrade head
```

### 4. Seed the demo environment (optional, but recommended)

```bash
uv run python -m scripts.seed        # or: make seed
```

Creates two demo users, a B2C e-commerce workspace and a B2B SaaS workspace with ~70k rows of
deterministic **synthetic** history (no real personal data, no external services), plus sample
CSVs under `data/sample/`. Use `make reset-demo` to wipe and regenerate.

```
duo@demo.example      / duo-demo-1234   owner of both workspaces
analyst@demo.example  / duo-demo-1234   analyst on B2C, viewer on B2B
```

### 5. Run

```bash
# terminal 1 — API on :8000
uv run uvicorn app.main:app --app-dir backend --reload

# terminal 2 — frontend on :5173 (proxies /api to :8000)
cd frontend && npm run dev
```

Open **http://localhost:5173** — sign in with a demo account above. API docs:
**http://localhost:8000/api/docs**.

### 6. Verify

```bash
uv run pytest          # backend tests
uv run ruff check .    # backend lint
uv run mypy            # backend type check
cd frontend && npm run test && npm run lint && npm run build
```

Or use the Makefile: `make test`, `make lint`, `make typecheck`, `make dev-backend`,
`make dev-frontend` (pass `NODE_DIR=<path-to-node>` if npm is not on PATH).

---

## Repository layout

```
duo/
├── backend/
│   ├── app/               # FastAPI app: api/, core/, db/, services/ (analytics, ml, intelligence)
│   ├── migrations/        # Alembic migrations
│   └── tests/             # pytest suites
├── frontend/
│   ├── src/               # app/, components/, features/, hooks/, services/, types/
│   └── tests/             # Vitest + Testing Library suites
├── data/                  # sample & generated data (synthetic, documented)
├── docs/                  # architecture, api, database, analytics, ml decisions
├── scripts/               # setup, seed, maintenance, evaluation
├── .github/workflows/     # CI (backend + frontend)
├── Makefile               # developer commands
└── pyproject.toml         # uv workspace (backend member + dev tooling)
```

---

## Roadmap

Phase-by-phase delivery (see `docs/development/`):

0. ✅ Foundation — app shell, health endpoints, migrations, lint/type/test, CI
1. ✅ Database schema, authentication, B2B/B2C workspaces, RBAC, synthetic seed data
2. ✅ Data Studio (CSV/Excel import, validation, mapping, quality reports, versions)
3. ✅ Shared analytics engine (metric registry, aggregations, statistics)
4. ✅ Business Intelligence (P&L, contribution reports, CSV export)
5. ✅ Customer Intelligence (RFM, cohorts, historical value, account health)
6. ✅ Product Intelligence (engagement, funnels, feature adoption, retention)
7. ✅ Market Intelligence (competitors, pricing, gaps, local sentiment)
8. ✅ Predictive Intelligence (forecasting, anomalies, churn risk, model registry)
9. ✅ Product Management Studio (backlog, RICE, roadmap, releases, experiments)
10. ✅ Decision Intelligence (recommendation engine + outcome tracking)
11. ✅ Integration, performance, global filters, full test pass
12. ✅ GitHub release: docs, diagrams, screenshots, contribution guides

Each phase ships with its own tests and a written summary in `docs/development/`.

---

## Known limitations

- Decision Intelligence rules use published fixed thresholds (ADR-024): reproducible and
  testable, but not tunable per workspace yet; `confidence` is an evidence strength, not a
  probability the advice is right. Rule findings are never linked across re-scans.
- Time series ship as JSON capped at 400 points per response; query counts are bounded
  by tested budgets (ADR-025) but payload size and caching are not.
- Data Studio ingests CSV/TSV/Excel (`.xlsx`/`.xlsm`) only; legacy `.xls` and live database
  or API sources are honestly rejected or reserved for later phases (ADR-010). Data Studio
  stores and scores data but computes no KPI itself — every KPI comes from the shared
  analytics engine (Phase 3, ADR-013).
- **Docker is intentionally not used** — the project runs directly with `uv` + `npm` by
  design decision (ADR-002).
- Auth tokens are kept in `localStorage` (ADR-009); fine for this threat model, would move to
  `httpOnly` cookies if third-party scripts were ever introduced.
- SQLite is the default database; PostgreSQL is supported through `DUO_DATABASE_URL` but has
  not been exercised in CI.
- Phase 1 data is synthetic and clearly labelled as such (`is_demo`, `source='synthetic'`).

---

## Testing

```bash
uv run pytest     # 276 backend tests
cd frontend && npm run test   # 80 frontend tests
```

Both suites run in CI on every push (`/.github/workflows/ci.yml`): ruff, mypy, Alembic
migrations, pytest / eslint, prettier, tsc, vitest and a production build.

---

## Screenshots

Captured from the running application (seeded demo workspace, `duo@demo.example`):

| | |
|---|---|
| ![Overview](docs/screenshots/overview.jpg) | ![Business Intelligence](docs/screenshots/business-intelligence.jpg) |
| **Overview** — key metrics with period comparisons | **Business Intelligence** — P&L, trend, CSV export |
| ![Predictive Intelligence](docs/screenshots/predictive-intelligence.jpg) | ![Decision Intelligence](docs/screenshots/decision-intelligence.jpg) |
| **Predictive Intelligence** — forecast with holdout MAE | **Decision Intelligence** — live rule scan ("3 created · 0 skipped") |

---

## Contributing

Read **[CONTRIBUTING.md](CONTRIBUTING.md)** — setup, the exact checks CI runs,
where each kind of change belongs, conventions and the PR checklist. Start with
the ADR log in [`docs/development/decisions.md`](docs/development/decisions.md)
for the "why" behind each decision, and [`docs/diagrams.md`](docs/diagrams.md)
for the request, data and recommendation flows.

## Licence

[MIT](LICENSE)
