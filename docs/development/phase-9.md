# Phase 9 — Product Management Studio: backlog, RICE, roadmap, releases, experiments (complete)

**Objective:** the sixth real dashboard module, answering "what should we build next, and
did the last thing work?" — prioritisation with the maths on show, milestones that group
the backlog, post-release usage measured from real events, and A/B statistics computed
locally. No dependencies added: stdlib `math` only (ADR-023), recharts (already present).

## What was implemented

### Scoring service (`backend/app/services/scoring.py`, ADR-023)

- **`rice(reach, impact, confidence, effort)`** = `(reach × impact × confidence) / effort`,
  rounded to 4 dp. Recomputed server-side on **every** write, so the stored
  `rice_score` can never drift from the inputs. Impossible inputs (reach < 0,
  impact ≤ 0, confidence outside (0, 1], effort ≤ 0) raise `InvalidScore` → 422.
- **`two_proportion_z_test`**: pooled standard error, `z = lift / se`,
  `p = erfc(|z| / √2)` (two-sided, standard library). Returns `(None, None, False)`
  when either arm has no sample — an undefined p-value is never reported as 0 or 1.
- **`quadrant(effort, impact, medians)`**: quick win / big bet / fill-in / time sink,
  split at the **median effort and median impact of the current backlog** (documented
  in the response `note`, not a hidden constant).

### Schema (`backend/app/models/product.py` + migration `c4f8a21d9b52`)

`feature_requests` gains **`feature_key`** (links to the tracked `features.key`) and
**`released_on`** — the two facts post-release monitoring needs. `alembic check` stays green.

### Endpoints (`backend/app/api/v1/studio.py`)

| Endpoint | What it computes |
|----------|------------------|
| `GET /{ws}/backlog` | Every feature request (RICE-descending) with stories, milestone name, **evidence resolution** and a per-stage tally; filters `stage`/`source`/`roadmap_id` |
| `POST /{ws}/backlog`, `PATCH /{ws}/backlog/{id}` | Create/update; score always recomputed; a transition to `released` stamps `released_on` (today unless given); foreign milestone → 404 |
| `GET /{ws}/backlog/{id}` | One feature with its stories |
| `POST /{ws}/backlog/{id}/stories`, `PATCH /{ws}/stories/{id}` | User stories with non-empty acceptance criteria (blank-only → 422), status transitions |
| `GET /{ws}/roadmap` | Milestones (target-date ordered) with linked features, `feature_count`, `total_rice` and the **unassigned** count |
| `POST /{ws}/roadmap`, `PATCH /{ws}/roadmap/{id}` | Milestone CRUD |
| `GET /{ws}/rice-matrix` | Impact/effort points with `quadrant`, the medians used, and an empty-state note when the backlog is empty |
| `GET /{ws}/releases` | Released features with **post-release usage** from `feature_events` in `[max(released_on, from), to]`: distinct users, total uses, `adoption_rate = users ÷ active subjects`. No `feature_key`/`released_on` → `usage: null` with an honest "Not tracked" note — never a fake zero |
| `GET /{ws}/experiments` | Experiments with per-variant results; control (first variant) shows `lift 0.0, p null` |
| `POST /{ws}/experiments` | ≥ 2 distinct variants; lift + z-test p computed against the first variant on the spot |
| `POST /{ws}/experiments/{id}/results` | Record/replace a variant; **changing the control recomputes every other arm**; first recorded result starts a draft experiment |

**Evidence resolution** (per item): `manual` → "Manual assumption — not linked to measured
evidence."; `analytics` ref → metric-registry label (`Metric: Revenue (currency)`),
`decision` ref → recommendation title, `market` ref → tracked feature or competitor-offered
key. Unresolvable refs report `resolved: false` with the failed ref in the note — evidence
is never asserted, it is checked.

### Frontend (`features/product-management/index.tsx`)

- **Backlog**: stage tally, per-feature evidence badge (green when resolved) with its
  note, the RICE line rendered as `800 = (1000 × 2 × 0.8) ÷ 2`, inline stories with
  criteria counts, an "Add feature" form (POST + cache invalidation) and an inline
  "Add user story" form per feature (newline-separated criteria).
- **Impact/effort matrix**: recharts scatter coloured by quadrant with median
  reference lines and a legend with live counts.
- **Roadmap**: milestone cards (status, target date, feature count, total RICE, linked
  features) plus the unassigned count.
- **Post-release monitoring**: per-release users / uses / adoption, or the amber
  "Not tracked" note.
- **Experiments**: variant table with n, rate, lift, p-value and a `significant` chip.

New `types/studio.ts` + `services/studio.ts`; Phase 9 fixtures/routes in `tests/fixtures.ts`.

## Tests

| Suite | Count | Focus |
|-------|-------|-------|
| `backend/tests/test_studio_api.py` | 16 | hand-math RICE (800, 83.3333, 5 input refusals), z-test (lift 0.1, p < 0.001, p = 1.0 for equal rates, null with no sample), quadrant labels, server-side score on create + recompute on patch (50 → 12.5), release-date stamping, evidence resolution (metric label, tracked feature, recommendation title, unresolved refs), stories (criteria trimming, blank/empty 422, status patch, 404), roadmap grouping (total_rice 800, unassigned 1, foreign milestone 404), matrix medians (7 / 3 → five hand-labelled quadrants), empty-state, release usage (2 users / 5 uses / adoption 1.0 from seeded `feature_events`, untracked → null), experiment stats (lift 0.1, p < 0.001, null p for n=0, duplicate/one-variant 422), control-update recompute (lift −0.1, p ≈ 0.14 → not significant), auth matrix (viewer read 200 / write 403, outsider 404, anonymous 401), foreign IDs 404 |
| `frontend/tests/productManagement.test.tsx` | 7 | RICE breakdown + evidence provenance, feature/story form POSTs, matrix quadrants + median note, roadmap milestone totals + unassigned, post-release usage vs untracked note, local experiment lift/significance, actionable error state |
| totals | **255 backend, 72 frontend** | ruff, mypy (93 files), `alembic check`, tsc, eslint, prettier, vite build all clean |

`navigation.test.tsx` now expects Decision Intelligence (Phase 10) as the pending module.

## Deferred

- Editing backlog items in the UI (the API supports full PATCH; the page ships create +
  stories first) — add inline editing when a drag-and-drop board is designed.
- Experiment **guardrails** (minimum sample, sequential testing) — the z-test is stated
  as fixed-horizon; no peeking is claimed or implied.
- Outcome tracking for released features beyond usage (did the metric that motivated the
  item actually move?) — ties into Decision Intelligence (Phase 10).
