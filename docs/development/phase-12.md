# Phase 12 — GitHub release: docs, diagrams, screenshots, contribution guides (complete)

**Objective:** the final phase — everything a visitor, reviewer or potential
contributor needs to understand, run and extend DUO without reading the source
first: a contribution guide, flow diagrams that go beyond the README's layer
picture, screenshots of the **real running application**, and a README that
tells the truth about what is done.

## What was implemented

### `CONTRIBUTING.md`

- **Principles first**: the five non-negotiables (no fake data, no paid APIs /
  Docker, single KPI source of truth, every number states its limits, 404 not
  403) with pointers to their ADRs.
- **Exact setup and check commands** — the same ones CI runs (`ruff`, `mypy`,
  `alembic check`, `pytest`; `tsc`, `eslint`, `prettier`, `vitest`,
  `vite build`), with the portable-Node Windows note (ADR-003) and the demo
  accounts table (ADR-008).
- **Where to make changes**: a table mapping areas (metrics, endpoints,
  parsers, rules, migrations, frontend modules) to their files and ADRs.
- **Conventions and a PR checklist** covering the honesty rules, migration
  discipline and documentation updates.

### `docs/diagrams.md`

Three Mermaid diagrams the static layer picture cannot show:

1. **Request lifecycle** — sequence from browser through the vite proxy,
   `require_permission` guard, service/registry to SQLite, with the deliberate
   401/403/404 semantics (ADR-006).
2. **Data flow** — one set of stored rows feeding every module through the
   shared analytics engine, including the Phase 9 ↔ Phase 10 evidence link.
3. **Recommendation lifecycle** — the ADR-024 state machine, noting that
   `implemented → outcome_measured` exists only via `POST /outcomes`.

### Screenshots (`docs/screenshots/`)

Captured from the **live app** (uvicorn :8000 + vite :5173, seeded demo data,
logged in as `duo@demo.example`) — not mocks, not fixtures:

| File | Page |
|------|------|
| `overview.jpg` | Overview — key metrics with period comparisons |
| `business-intelligence.jpg` | Business Intelligence — P&L/trend with CSV export |
| `predictive-intelligence.jpg` | Predictive Intelligence — forecast chart with holdout MAE |
| `decision-intelligence.jpg` | Decision Intelligence — rule scan result ("3 created · 0 skipped") and recommendation cards |

The Decision Intelligence capture was taken **after running a real rule scan**
against the seeded workspace, so it shows live findings rather than an empty
state. The README embeds all four.

### README

Roadmap marks Phase 12 ✅, current status updated, the Contributing section now
links `CONTRIBUTING.md`, and a Screenshots section embeds the captures.

## Tests

No production code changed in this phase; the release gate is the full pass:

| Suite | Count |
|-------|-------|
| backend (`pytest`, `ruff`, `mypy`, `alembic check`) | **276** green |
| frontend (`tsc`, `eslint`, `prettier`, `vitest`, `vite build`) | **80** green |

## Deferred

- **CI screenshots / visual regression**: captures are manual and refreshed
  with the app running; no pixel-diff tooling was added (it would need a
  browser dependency install).
- **GitHub issue/PR templates**: the PR checklist lives in `CONTRIBUTING.md`;
  repository templates can be added when the project starts taking external
  contributions.
