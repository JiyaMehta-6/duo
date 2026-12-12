# Contributing to DUO

Thanks for your interest in DUO. This document is the single source of truth for
how to work on the project: setup, the commands that must pass, and the
conventions that keep the codebase honest.

## Principles

These are the project's non-negotiables (each has an ADR in
[`docs/development/decisions.md`](docs/development/decisions.md)):

1. **No fake data, ever.** Missing input is an honest gap (`null`, an explicit
   "not tracked" label, a 422 with the reason) — never a placeholder chart,
   hardcoded metric or invented 0 % (ADR-004).
2. **No paid APIs or services, no Docker.** Everything runs locally with `uv`
   and `npm` (ADR-001, ADR-002).
3. **The shared analytics engine is the only KPI source of truth.** Modules
   consume registered metrics; they never compute their own numbers
   (ADR-013).
4. **Every number states its limits.** Confidence, p-values and forecasts ship
   with their method and their caveats; `null` stays `null` (ADR-019, ADR-022).
5. **Cross-workspace access returns 404, not 403** — existence itself is not
   disclosed (ADR-006).

## Prerequisites

- **Python ≥ 3.14** managed by [uv](https://docs.astral.sh/uv/) — dependencies
  live in the single root `.venv` (ADR-001). Never install into a global
  environment.
- **Node.js** (any recent LTS). On Windows without `npm` on `PATH`, point at a
  portable install (ADR-003):

  ```powershell
  $env:Path = "D:\tools\node-v26.14.0-win-x64;" + $env:Path
  ```

## Setup

```bash
uv sync                     # backend deps into .venv
cd frontend && npm install  # frontend deps
cd ..
uv run alembic -c backend/alembic.ini upgrade head   # schema
uv run python -m scripts.seed                        # synthetic demo data (~70k rows)
```

Demo accounts (reserved `.example` TLD, ADR-008):

| Email | Password | Access |
|-------|----------|--------|
| `duo@demo.example` | `duo-demo-1234` | owner of both workspaces |
| `analyst@demo.example` | `duo-demo-1234` | analyst (B2C), viewer (B2B) |

## Running locally

```bash
# terminal 1 — API on :8000
make dev-backend            # uv run uvicorn app.main:app --app-dir backend --port 8000

# terminal 2 — frontend on :5173 (vite proxies /api → :8000)
make dev-frontend
```

## Checks that must pass before any push

CI (`.github/workflows/ci.yml`) runs all of these on every push; run the same
locally first:

```bash
# backend
uv run ruff check .
uv run mypy                          # scopes backend/app, backend/tests, scripts
uv run alembic -c backend/alembic.ini check   # must report no new operations
uv run pytest                        # 276 tests

# frontend (from frontend/)
npx tsc --noEmit
npx eslint .
npx prettier --check .
npx vitest run                       # 80 tests
npx vite build
```

Or use the Makefile wrappers: `make lint`, `make typecheck`, `make test`.

## Where to make changes

| Area | Start here |
|------|-----------|
| Registered metrics / KPIs | `backend/app/services/analytics/registry.py` (ADR-013, ADR-014) |
| New endpoint | `backend/app/api/v1/`, registered in `api/v1/__init__.py`; schemas in `backend/app/schemas/` |
| Data quality / import | `backend/app/services/parsers/`, `quality.py` (ADR-010 – ADR-012) |
| Rule engine / recommendations | `backend/app/services/rules.py` (ADR-024) |
| Scoring & statistics | `backend/app/services/scoring.py`, `stats.py`, `predictive/` |
| Migrations | `uv run alembic -c backend/alembic.ini revision --autogenerate` — commit the new revision, never edit an existing one |
| Frontend feature module | `frontend/src/features/<module>/index.tsx` + `src/services/<module>.ts` + `src/types/<module>.ts` |
| Frontend tests | `frontend/tests/*.test.tsx`; shared stubs in `tests/fixtures.ts` |

## Conventions

- **Python**: type annotations everywhere (mypy enforces it), `ruff` rules
  including B905 (`zip(..., strict=...)`), docstrings explain *why*, not
  *what*. Tests assert hand-computed numbers, not snapshots.
- **TypeScript**: strict, pinned ~5.9 (ADR-005); every query has `retry: 1`;
  every interactive element has a unique `data-testid`.
- **Tests**: one behaviour per test, named for the contract it proves. A fix
  ships with a regression test.
- **ADRs**: cross-cutting decisions go into `docs/development/decisions.md`
  with the next `ADR-0NN` number, the same `Context / Decision / Consequences`
  shape, and a phase summary in `docs/development/phase-N.md`.
- **Commit messages**: imperative subject, body explains what and why (see
  `git log` for the house style).

## Pull request checklist

- [ ] `uv run pytest`, `ruff`, `mypy`, `alembic check` green
- [ ] `tsc`, `eslint`, `prettier`, `vitest`, `vite build` green
- [ ] New behaviour covered by tests; no placeholder/fake data introduced
- [ ] Migration added (with revision) if the schema changed, and `alembic check` clean
- [ ] ADR / phase doc / README updated when behaviour or scope changed
- [ ] No Docker files, no new paid dependencies, no secrets in the tree

## Licence

By contributing you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
