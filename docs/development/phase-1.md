# Phase 1 — Schema, authentication, workspaces and synthetic data (complete)

**Objective:** the full database schema, real authentication, B2B/B2C workspace isolation with
RBAC, and a reproducible synthetic dataset that later phases can actually analyse.

## What was implemented

### Data model — 33 tables

All tables live under `backend/app/models/` and are registered on one `Base.metadata`, which is
what Alembic autogenerates from. Two base mixins keep the schema consistent:

- `TimestampMixin` — `created_at` / `updated_at` (naive UTC).
- `WorkspaceScopedMixin` — every analytically relevant table carries `workspace_id`, so data
  isolation is enforced by the schema, not by convention.

| Group | Tables |
|-------|--------|
| Identity & tenancy | `users`, `workspaces`, `workspace_members`, `business_profiles` |
| B2C commerce | `customers`, `products`, `transactions`, `transaction_items`, `inventory_records` |
| B2B SaaS | `accounts`, `contacts`, `subscriptions`, `features`, `feature_events` |
| Behaviour | `events` |
| Data engineering | `datasets`, `dataset_versions`, `data_imports` |
| Product & market | `product_roadmap`, `user_stories`, `feature_requests`, `competitors`, `competitor_products`, `competitor_prices`, `review_sentiments` |
| ML | `model_registry`, `model_runs`, `predictions`, `recommendations`, `recommendation_outcomes` |
| Experimentation & decisions | `experiments`, `experiment_results` |
| Governance | `audit_logs` |

B2B and B2C deliberately use **separate tables** rather than one polymorphic entity table —
see ADR-007.

### Backend

| File | Purpose |
|------|---------|
| `app/models/*.py` | 33 tables, enums (`MemberRole`, `BusinessModel`, status enums…) |
| `app/core/security.py` | bcrypt hashing (12 rounds), HS256 token create/decode |
| `app/core/audit.py` | `log_audit()` — every security-relevant action is recorded |
| `app/core/constants.py` | role ordering, capability permissions, `KNOWN_EVENT_TYPES` |
| `app/api/deps.py` | `get_current_user`, `workspace_access(required_role)`, `require_permission()` |
| `app/api/v1/auth.py` | register / login / me |
| `app/api/v1/workspaces.py` | workspace CRUD, members, business profile |
| `app/schemas/` | Pydantic request/response contracts |
| `migrations/versions/1ea1ac827f6b` | Phase 1 domain schema (33 tables) |

**Endpoints added**

```
POST   /api/v1/auth/register          POST   /api/v1/auth/login          GET /api/v1/auth/me
GET    /api/v1/workspaces             POST   /api/v1/workspaces
GET    /api/v1/workspaces/{id}        PATCH  /api/v1/workspaces/{id}     DELETE /api/v1/workspaces/{id}
GET    /api/v1/workspaces/{id}/members      POST   /api/v1/workspaces/{id}/members
PATCH  /api/v1/workspaces/{id}/members/{m}  DELETE /api/v1/workspaces/{id}/members/{m}
GET    /api/v1/workspaces/{id}/profile      PATCH  /api/v1/workspaces/{id}/profile
```

**RBAC model** (`owner > admin > analyst > viewer`)

| Capability | owner | admin | analyst | viewer |
|---|---|---|---|---|
| Read workspace, members, profile | ✅ | ✅ | ✅ | ✅ |
| Rename workspace, edit profile | ✅ | ✅ | ❌ | ❌ |
| Manage members, grant roles | ✅ | ✅ | ❌ | ❌ |
| Delete workspace | ✅ | ❌ | ❌ | ❌ |
| Leave the workspace (self) | ✅ | ✅ | ✅ | ✅ |

Additional invariants enforced in the API and covered by tests:

- A workspace must always keep **at least one owner** (demotion and self-removal both blocked with 409).
- Only an owner can grant the owner role; an admin cannot remove or demote an owner.
- Cross-workspace access returns **404, not 403**, so workspace existence never leaks (ADR-006).
- Unknown email on invite → 404; already-a-member → 409; account enumeration on login is
  impossible (identical 401 for unknown email and wrong password).

### Synthetic data

`scripts/seed/` generates everything locally with fixed seeds — no external data, no real
personal data, no paid services.

| Command | Effect |
|---------|--------|
| `uv run python -m scripts.seed` | Seed if empty (idempotent) |
| `uv run python -m scripts.seed --reset` | Drop all tables and regenerate |
| `make seed` / `make reset-demo` | Aliases for the above |

A full seed writes **69,891 dataset rows** (45,746 B2C + 24,145 B2B) on top of the users,
workspaces, memberships and business profiles.

The generated data is **internally consistent and intentionally patterned** so later phases have
something real to find:

- **B2C** (`seed=42`) — 240 products, 3,000 customers, 4,449 orders, 8,250 line items,
  29,567 events over 18 months, with weekly seasonality and channel quality differences
  (referral/email retain far better than paid social).
- **B2B** (`seed=7`) — 220 accounts, 339 contacts, 220 subscriptions, 10,605 feature-usage rows,
  12,749 events over 24 months, where **low-adoption accounts churn roughly 3× more than
  high-adoption ones** and high-adoption accounts expand revenue.
- **10 CSV files** (69,639 rows) under `data/sample/` so Data Studio (Phase 2) has realistic
  files to import.

Demo accounts (password `duo-demo-1234`):

```
duo@demo.example      owner of both workspaces
analyst@demo.example  analyst on B2C, viewer on B2B
```

The `.example` TLD is reserved by RFC 2606 and deliberately non-routable — see ADR-008.

### Frontend

| File | Purpose |
|------|---------|
| `src/services/api.ts` | Fetch wrapper: Bearer token, safe error mapping, 401 → `duo:unauthorized` |
| `src/app/AuthProvider.tsx` | Session bootstrap from stored token, login/register/logout |
| `src/app/WorkspaceProvider.tsx` | Workspace list, persistence of the active workspace, creation |
| `src/app/routes.tsx` | `ProtectedRoute` / `PublicOnlyRoute` guards around the shell |
| `src/features/auth/AuthForm.tsx` | Shared login + registration form (react-hook-form + Zod) |
| `src/features/workspaces/CreateWorkspacePage.tsx` | Create a B2B or B2C workspace |
| `src/components/layout/WorkspaceSwitcher.tsx` | Top-bar switcher with the business-model badge |
| `src/components/layout/UserMenu.tsx` | Current user + sign out |
| `src/features/settings/index.tsx` | Workspace details, business profile, member management |

Settings is fully RBAC-aware: a viewer sees read-only fields, no role dropdowns and no invite
form, with an explicit note naming their role.

## Commands executed

```bash
uv run alembic -c backend/alembic.ini revision --autogenerate -m "phase 1 domain schema"
uv run alembic -c backend/alembic.ini upgrade head       # 3fd5eb331043 -> 1ea1ac827f6b
uv run ruff check .                                      # All checks passed
uv run mypy                                              # 45 files, no issues
uv run pytest                                            # 37 passed
uv run python -m scripts.seed --reset                    # 69,891 dataset rows + 10 CSVs (69,639 rows)
npm run lint && npm run format:check && npm run typecheck # clean
npm run test                                             # 21 passed
npm run build                                            # ✓ built (459 kB / 141 kB gzip)
```

## Test results

- Backend: **37/37 passed** (ruff ✅, mypy ✅, 45 files)
- Frontend: **21/21 passed** (eslint ✅, prettier ✅, tsc ✅, build ✅)
- Live smoke test against a running server: health, login as a seeded demo user, workspace
  listing, B2B profile, member list, RBAC denial (403), registration (201), duplicate email
  (409), non-member read (404), weak password (422) — all as specified.

### What the tests actually prove

- `test_auth.py` — registration, login, token handling, bcrypt storage, identical 401 for
  unknown account vs wrong password (no account enumeration).
- `test_workspaces.py` — creator becomes owner, workspace switching, **cross-workspace isolation
  (404)**, role enforcement, owner-only deletion, last-owner protection, voluntary leave, audit
  trail.
- `test_seed.py` — referential integrity (zero orphan rows), workspace scoping of every row,
  the **adoption→churn correlation is statistically real**, repeat purchasers exist, CSV export
  matches the generated data, and seeded demo accounts can actually log in.
- `test_config.py` — production refuses to start with the development secret, a short secret, or
  debug enabled.
- `tests/auth.test.tsx` — sign-in, sign-out path, server-side rejection, form validation,
  registration, session bootstrap.
- `tests/workspaces.test.tsx` — switcher, workspace creation payload, settings for owner and
  viewer, failed-save error surfacing.

## Bug found and fixed during Phase 1

The live smoke test caught a bug the unit tests missed: demo accounts were seeded as
`duo@demo.local`, but `email-validator` rejects `.local` as a reserved special-use TLD, so
`POST /auth/login` returned **422** for every seeded account. Fixed by moving demo accounts to
the reserved `.example` TLD (ADR-008) and adding `test_seeded_demo_accounts_can_log_in`, which
would fail if it ever regressed.

## Known issues / notes

- Tokens are stored in `localStorage` (ADR-009) — acceptable for this project's threat model;
  revisit if the app ever embeds third-party scripts.
- `uv sync` emits a harmless hardlink warning on this machine (set `UV_LINK_MODE=copy`).
- Starlette deprecation warning about `httpx2` for the test client — revisit on FastAPI upgrade.
- Modules 01–08 remain honest `ModulePending` states; the shared analytics engine arrives in
  Phase 3.

## Next phase

**Phase 2 — Data Studio:** CSV/Excel import, column mapping, validation and quality reports,
dataset versioning — consuming the sample files produced by `make seed`.
