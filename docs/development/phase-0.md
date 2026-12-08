# Phase 0 — Project foundation (complete)

**Objective:** a working application foundation: backend with health endpoints and migrations,
frontend shell with routing, lint/type/test tooling, CI, and verified local startup.

## What was implemented

### Backend (`backend/`)

| File | Purpose |
|------|---------|
| `app/main.py` | FastAPI app factory, CORS, safe error handlers (no stack traces in production), `/` meta route |
| `app/core/config.py` | `pydantic-settings` config from `DUO_*` env vars / `.env` |
| `app/db/base.py` | Shared `DeclarativeBase` for all models and Alembic autogenerate |
| `app/db/session.py` | Engine, session factory, `get_db` FastAPI dependency |
| `app/api/v1/health.py` | `GET /api/v1/health` (liveness), `GET /api/v1/health/db` (readiness + latency) |
| `alembic.ini`, `migrations/` | Alembic wired to app metadata; baseline revision `3fd5eb331043` |
| `tests/test_health.py`, `tests/conftest.py` | 5 tests, isolated temp SQLite DB |

### Frontend (`frontend/`)

| File | Purpose |
|------|---------|
| `src/app/App.tsx` | QueryClientProvider + router (per-instance query client for test isolation) |
| `src/app/routes.tsx` | 10 routes + 404 |
| `src/app/navigation.ts` | Single source of truth for sidebar/route labels |
| `src/components/layout/` | `AppShell` (top bar with workspace/date slots), `Sidebar` |
| `src/components/common/` | `StatusIndicator` (live API status), `PageHeader`, `ModulePending`, `states` (loading/error/empty), `NotFoundPage` |
| `src/services/` | Typed fetch wrapper with safe error mapping; health service |
| `src/hooks/useHealth.ts` | TanStack Query hooks (30s polling) |
| `src/features/*` | Overview (live data) + 8 honest module-pending pages + settings |
| `tests/` | 6 tests: navigation, 404, live status, DB status, API-offline error state |

### Repository

`.env.example`, `.gitignore`, `Makefile`, `LICENSE` (MIT), `README.md`,
`.github/workflows/ci.yml` (backend + frontend jobs), `data/README.md`,
`docs/development/{decisions,phase-0}.md`.

## Commands executed

```bash
uv sync --locked                       # 41 packages in the single root .venv
uv run ruff check .                    # All checks passed
uv run mypy                            # Success: no issues in 10 files
uv run pytest                          # 5 passed
uv run alembic -c backend/alembic.ini upgrade head   # 3fd5eb331043 baseline
npm install                            # 278 packages, 0 vulnerabilities
npm run lint && npm run format:check   # clean
npm run typecheck                      # clean
npm run test                           # 6 passed
npm run build                          # ✓ built (315 kB / 99.6 kB gzip)
```

Live smoke test: backend `:8000` + Vite `:5173` started; `/api/v1/health`,
`/api/v1/health/db`, the Vite proxy path, the app HTML and `/api/docs` all returned 200.

## Test results

- Backend: **5/5 passed** (ruff ✅, mypy ✅)
- Frontend: **6/6 passed** (eslint ✅, prettier ✅, tsc ✅, build ✅)

## Known issues / notes

- `uv sync` emits a hardlink warning on this machine (cache and venv on different
  filesystems) — performance only, set `UV_LINK_MODE=copy` to silence.
- Starlette emits a deprecation warning suggesting `httpx2` for the test client; harmless,
  revisit when upgrading FastAPI.
- Docker intentionally excluded (ADR-002).
- Node runs from a portable install (`D:\tools\node-v26.14.0-win-x64`), `npm.cmd` only
  (ADR-003).

## Exact commands to start the application

```bash
# backend (terminal 1)
uv run uvicorn app.main:app --app-dir backend --reload

# frontend (terminal 2)
cd frontend && npm run dev     # use npm.cmd if PowerShell blocks npm.ps1
```

Open http://localhost:5173 — API docs at http://localhost:8000/api/docs.

## Next phase

**Phase 1 — Database and business workspaces:** full schema + migrations, authentication,
workspace creation/switching (B2B/B2C), RBAC, synthetic datasets and seed scripts.
