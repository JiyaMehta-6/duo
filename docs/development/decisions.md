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

---

## ADR-006 — Cross-workspace access returns 404, not 403

**Context.** A workspace the caller does not belong to is both invisible and forbidden to them.
Returning 403 confirms that an ID exists, which turns the API into an existence oracle: anyone
could enumerate workspace IDs and learn how many tenants the deployment has.

**Decision.** `workspace_access()` in `backend/app/api/deps.py` raises **404** when the caller
has no membership, and only raises **403** (naming the required role) once membership is
established but the role is too low. The 404 body is identical to a genuinely missing workspace.

**Consequences.**

- Non-members cannot distinguish "does not exist" from "not yours".
- Members still get an actionable 403 that states which role is required, so the UI can explain
  the denial instead of showing a dead end.
- Covered by `test_non_member_cannot_read_workspace` and `test_non_member_cannot_list_members_or_mutate`.

---

## ADR-007 — Separate tables for B2B and B2C entities

**Context.** Both models need an "entity that buys from us" — a `Customer` in B2C and an
`Account` in B2B — and the obvious shortcut is one table with a `type` column.

**Decision.** Keep `customers` / `transactions` / `transaction_items` / `inventory_records` for
B2C and `accounts` / `contacts` / `subscriptions` / `feature_events` for B2B. Only truly shared
concerns (`users`, `workspaces`, `events`, `audit_logs`, the Data Studio tables) are shared.

**Consequences.**

- No column that is meaningless for half the rows (e.g. `seats` on a retail customer, or
  `subscription` on a one-off order); no nullable-column soup.
- Each side's constraints and indexes can be exact rather than conditional.
- The cost is paid in Phase 3: the shared analytics engine must normalise both shapes into one
  metric registry. That is the platform's whole point, so the work is done once, deliberately,
  rather than papered over with polymorphic queries.
- Business-model-specific profile defaults (`sales_cycle_days` for B2B, `target_repeat_rate`
  for B2C) follow the same rule: same table, disjoint config keys.

---

## ADR-008 — Demo accounts use the reserved `.example` TLD

**Context.** The first seed used `duo@demo.local`. `email-validator` (pulled in by Pydantic's
`EmailStr`) rejects `.local` as a special-use TLD, so **every seeded demo account failed to log
in with a 422**. The bug was invisible to the unit tests, which register users through the API
with `example.com` addresses, and was only found by the live smoke test.

**Decision.** Demo accounts are `duo@demo.example` and `analyst@demo.example`. `.example` is
reserved by RFC 2606 for documentation, so it is both valid for the validator and guaranteed
never to resolve to a real mailbox.

**Consequences.**

- `test_seeded_demo_accounts_can_log_in` now logs in through the real API as both seeded users
  and asserts a 200, so the failure mode cannot come back.
- Same class of mistake is avoided for future fixtures: never use `.local`, `.test` or
  `.invalid` in an address that must pass validation.

---

## ADR-009 — Session token in `localStorage`

**Context.** Authentication needs to survive a page reload. The alternatives are an `httpOnly`
cookie (stronger against XSS, but introduces CSRF handling and cross-origin cookie plumbing
while the Vite dev server proxies to a different port) or in-memory state only (lost on
reload).

**Decision.** Store the JWT in `localStorage` under `duo.token` and send it as
`Authorization: Bearer …`. A 401 from any request clears it and emits `duo:unauthorized`, which
the `AuthProvider` listens for to return the UI to the login screen.

**Consequences.**

- Simple, testable and works unchanged behind the dev proxy.
- The token is readable by any script on the page, so it is only as safe as the frontend's XSS
  posture. Acceptable here: there is no third-party script, the token expires in 30 minutes, and
  the app is not handling real personal data.
- If the app ever embeds third-party widgets or serves multiple origins, move to `httpOnly`
  `SameSite=Strict` cookies and add CSRF protection.
