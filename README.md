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
| 01 | Business Intelligence | Revenue, margins, P&L, KPI scorecards | ⏳ Phase 4 |
| 02 | Customer Intelligence | RFM, CLV, retention, cohorts, churn | ⏳ Phase 5 |
| 03 | Product Intelligence | Events, funnels, engagement, adoption | ⏳ Phase 6 |
| 04 | Market Intelligence | Competitors, pricing, local sentiment | ⏳ Phase 7 |
| 05 | Predictive Intelligence | Forecasting, churn, anomaly ML models | ⏳ Phase 8 |
| 06 | Product Management | Roadmap, backlog, RICE scoring | ⏳ Phase 9 |
| 07 | Decision Intelligence | Evidence-backed recommendations | ⏳ Phase 10 |
| 08 | Data Studio | Import, validate, map, version datasets | ⏳ Phase 2 |

**Current status: Phase 0 (project foundation) complete.** The application shell, health
endpoints, migrations, lint/type/test tooling and CI are implemented and tested. Modules are
delivered phase by phase; unimplemented modules display an honest "scheduled for Phase N"
state — **never fake charts or hardcoded metrics**.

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
formula per KPI, documented in `docs/analytics/`.

---

## Technology stack

| Layer | Choices | Cost |
|-------|---------|------|
| Frontend | React 19, TypeScript 5.9, Vite 8, Tailwind CSS 4, TanStack Query, React Router 7, Recharts, Zod | Free / OSS |
| Backend | Python 3.14, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, Uvicorn | Free / OSS |
| Database | SQLite (default), PostgreSQL (optional deployment) | Free / OSS |
| ML | scikit-learn, XGBoost, statsmodels (later phases) | Free / OSS |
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

### 4. Run

```bash
# terminal 1 — API on :8000
uv run uvicorn app.main:app --app-dir backend --reload

# terminal 2 — frontend on :5173 (proxies /api to :8000)
cd frontend && npm run dev
```

Open **http://localhost:5173** — the overview page shows live API/database status fetched
from the backend. API docs: **http://localhost:8000/api/docs**.

### 5. Verify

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

Phase-by-phase delivery (see `docs/development/roadmap.md`):

0. ✅ Foundation — app shell, health endpoints, migrations, lint/type/test, CI
1. Database schema, authentication, B2B/B2C workspaces, synthetic seed data
2. Data Studio (CSV/Excel import, validation, mapping, quality reports)
3. Shared analytics engine (metric registry, aggregations, statistics)
4–8. Business / Customer / Product / Market / Predictive intelligence
9. Product Management Studio (RICE, roadmap, experiments)
10. Decision Intelligence (recommendation engine + outcome tracking)
11. Integration, performance, global filters, full test pass
12. GitHub release: docs, diagrams, screenshots, contribution guides

---

## Known limitations (Phase 0)

- Only the foundation is implemented; modules 01–08 are scheduled and clearly labelled as
  pending in the UI.
- **Docker is intentionally not used** — the project runs directly with `uv` + `npm` by
  design decision (see `docs/development/decisions.md`).
- No authentication yet (arrives in Phase 1). The local dev server exposes only health
  endpoints; do not expose it publicly without Phase 1 security controls.
- Sample datasets arrive in Phase 1.

---

## Contributing

Contributions are welcome once Phase 1 lands — see `CONTRIBUTING.md` (Phase 12).

## Licence

[MIT](LICENSE)
