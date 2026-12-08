# Architectural decisions

Recorded as they are made. Each entry: context → decision → consequences.

---

## ADR-001 — Single root virtual uv project with a `backend` workspace member

**Context.** The spec suggests `backend/pyproject.toml` holding backend dependencies, while the
existing repository already had a uv-managed root `.venv` that must remain the only environment.

**Decision.** The root `pyproject.toml` is a *virtual* project (`[tool.uv] package = false`)
that depends on the `duo-backend` workspace member via `[tool.uv.sources] duo-backend =
{ workspace = true }`. Runtime dependencies live in `backend/pyproject.toml`; dev tooling
(pytest, ruff, mypy, httpx) lives in the root `[dependency-groups] dev`.

**Consequences.**

- `uv sync` installs everything into the single root `.venv` — no second environment.
- A plain `uv sync` does **not** install workspace-member dependencies unless the root depends
  on the member; this was verified during Phase 0 and is why the root depends on `duo-backend`.
- Code runs un-packaged: `uv run uvicorn app.main:app --app-dir backend` (runtime) and
  `pythonpath = ["backend"]` (pytest).

---

## ADR-002 — No Docker

**Context.** The specification lists Docker/Docker Compose in the repository structure, but
Docker is not installed on the development machine and the user explicitly requested that
Docker not be used.

**Decision.** The project runs directly with `uv` (backend) and `npm` (frontend). No
`Dockerfile`, `docker-compose.yml` or `.dockerignore` are provided.

**Consequences.**

- Local startup is two commands (see README quick start).
- Containerised deployment is out of scope; if needed later it can be added as an optional,
  clearly-labelled contribution without becoming a requirement for development or CI.

---

## ADR-003 — Portable Node.js, `npm.cmd` on Windows

**Context.** Node.js is not installed system-wide; PowerShell execution policy blocks
`npm.ps1`.

**Decision.** Use an official portable Node.js zip (v26.14.0) and invoke `npm.cmd` directly.
The policy is not modified and nothing is installed system-wide.

**Consequences.** Commands include the Node directory on `PATH` (see `Makefile` `NODE_DIR`
variable). CI installs Node with `actions/setup-node@v7`.

---

## ADR-004 — Honest module states instead of placeholder dashboards

**Context.** The specification forbids placeholder pages that pretend to be functional and
hardcoded chart values.

**Decision.** Unimplemented modules render a `ModulePending` component stating the delivering
phase and its planned deliverables. The Overview page shows only live data actually available
in Phase 0 (API/database health from the backend).

**Consequences.** Users always see truthful states; no fake metrics exist anywhere in the UI.

---

## ADR-005 — TypeScript 5.9 instead of 7.x

**Context.** TypeScript 7 (native port) is current, but `typescript-eslint` supports
`>=4.8.4 <6.1.0`.

**Decision.** Pin `typescript ~5.9.3` for frontend type checking and lint compatibility.

**Consequences.** Upgrade to TS 7 once typescript-eslint announces support.
