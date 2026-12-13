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

**Status (Phase 10).** The `ModulePending` component and every placeholder page were deleted
once each module shipped for real; the underlying rule — never render fake data — remains in
force (see ADR-024).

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

---

## ADR-010 — File parsers on the Python standard library only

**Context.** Phase 2 needs CSV and Excel ingestion. The usual choice is `pandas` +
`openpyxl`, but every dependency added to the lock file is a supply-chain surface, a CI
rebuild and a maintenance obligation for a portfolio project that must stay reproducible.

**Decision.** Parse with the standard library alone: `csv` for delimited files (with
sniffing of delimiter, encoding, BOM and NUL bytes), and `zipfile` + `xml.etree.iterparse`
for the OOXML parts of `.xlsx` (workbook/sheet relationships, shared strings, cell types).
`python-multipart` was already installed for FastAPI, so the upload endpoint added nothing
either.

**Consequences.**

- `uv.lock` is unchanged by Phase 2; `uv sync --locked` in CI keeps working as-is.
- Supported formats are honestly scoped: CSV/TSV/Excel now, live connections later
  (ADR-004 established honest module states; its `ModulePending` component was retired in
  Phase 10).
- Excel support covers the workbook formats people actually export (`.xlsx`/`.xlsm` with
  shared strings, inline strings and ISO dates). Legacy `.xls` (OLE2) is rejected with a
  clear error rather than silently mis-parsed.

---

## ADR-011 — Ambiguous dates resolve day-first

**Context.** `03/04/2026` is either 3 April (day-first) or 4 March (month-first), and a file
that mixes both conventions cannot be resolved by a single layout at all.

**Decision.** Date parsing inspects the column's sample before coercion. If every value is
covered by one layout, that layout is locked for the whole column — including the two
ambiguous cases, which resolve **day-first** when both readings parse (`01/02/2024`) and
**month-first** when the data proves it (`12/25/2024`). If no single layout covers the
sample (a genuinely mixed file), the full ordered list of formats is kept and each value is
tried against all of them, so `2024-01-15` and `15/01/2024` in the same column both import.
Values that no layout can parse become validation errors with the offending text quoted.

**Consequences.**

- Day-first matches the project's EU-leaning synthetic data (`14/03/2026` style) and is
  deterministic: the same file always produces the same version.
- Mixed but individually unambiguous files import without hand-editing; only truly
  unparseable dates are rejected, per row.
- The rules are pinned by `backend/tests/test_inference.py`
  (`test_detect_date_format_picks_day_first_when_ambiguous`,
  `test_detect_date_format_resolves_month_first_when_unambiguous`,
  `test_detect_date_format_keeps_all_options_for_mixed_files`) so they cannot drift.

---

## ADR-012 — Quality weights favour validity

**Context.** A single headline "quality score" is only meaningful if its weighting is
written down. Equal weights would hide the difference between "values are wrong" and
"values are missing".

**Decision.** `score = 0.25·completeness + 0.35·validity + 0.20·uniqueness +
0.20·consistency`, computed over the *imported* rows (rejected rows are reported separately
and never dilute the score). Completeness and validity measure the data itself; uniqueness
and consistency measure identity risk (duplicate identifiers, type/format disagreements)
and therefore share the remaining weight equally.

**Consequences.**

- Invalid values cost more than missing ones: a file full of unparseable dates scores
  lower than one with clean blanks.
- The weights are returned inside every `QualityReport`, so the UI and tests read them from
  the API instead of hard-coding them (`test_quality.py` asserts the exact weighting).
- Scores are comparable across versions of the same dataset, which is what the version
  history table shows; they are not comparable across kinds (a `custom` dataset without an
  identifier reports `has_identifier: false` and scores `uniqueness = 1.0`, since there is
  no identifier to duplicate).

---

## ADR-013 — The metric registry is the single source of truth for KPIs

**Context.** A "KPI" can be defined in a SQL query, a backend schema, a frontend
component and a dashboard panel — four places to disagree. Phase 3 is the moment to pick
one.

**Decision.** Every metric is a `MetricDefinition` in
`backend/app/services/analytics/registry.py`: key, label, description, documented formula,
unit (`currency`/`ratio`/`count`), category, kind, the business models it applies to and
the dimensions it can be broken down by. The API's catalog and scorecard endpoints serve
this metadata; the engine must expose **exactly one computer per registered key** (a test
asserts set equality in both directions); `DEFAULT_SCORECARD` (each model's Overview
strip) lives there too. The frontend formats values by `unit` and never hard-codes a KPI
list, label or formula.

**Consequences.**

- Adding a metric = one registry entry + one engine function + tests; anything less fails
  `test_every_registered_metric_has_exactly_one_computer`.
- A metric that does not belong to the workspace's business model is a **404** (ADR-006
  style: it does not exist *for this caller*), so a B2C UI can never render `mrr`.
- Docs cannot drift from behaviour: `formula` and `description` are rendered directly in
  the UI, and the phase docs quote the same registry.

---

## ADR-014 — Flow, stock and derived metrics (and what a breakdown means)

**Context.** "Revenue in January" and "MRR on 31 January" are different *kinds* of
quantity: one accumulates over a period, the other is a snapshot. Mixing them silently
produces charts that are wrong in ways nobody can see.

**Decision.** Every metric declares a `kind`:

- **flow** — summed in SQL per UTC day, folded to week/month buckets in Python
  (`revenue`, `orders`, `new_accounts`, …).
- **stock** — rows fetched once, evaluated in Python *as of each bucket end* (`mrr`,
  `seats`, `customers_total`); the range total is as of the range end.
- **derived** — composed from other metrics through the memoised evaluation context
  (`aov = revenue ÷ orders`, `arr = mrr × 12`, `churn_rate`, `net_new_accounts`, …).

Distinct metrics union `(day, entity)` pairs in Python so repeats never inflate counts.
Breakdown dimensions are declared per model — B2C: `channel`, `country`, `acquisition`;
B2B: `segment`, `country`, `plan` — and a `category` dimension is deliberately deferred
(order-level vs line-level allocation is ambiguous; decide before Phase 6). `churn_rate`
divides churned accounts by the accounts **at risk during** the same bucket (same rows on
both sides), so it can never exceed 100%. MRR uses the stored `mrr_amount` of currently
live subscriptions; replaying the `changes` history is deferred to Phase 4.

**Consequences.**

- A metric's value is identical whether it arrives as a series, a scorecard cell or a
  later dashboard panel — one engine, one answer.
- `null` always means "undefined" (no denominator, no at-risk base), never `0`; the UI
  renders `—`.
- The kind is exposed in the catalog (`kind` field), so dashboards can choose sensible
  defaults (stock metrics are not summed across buckets).

---

## ADR-015 — Calendar buckets, guard rails and rounding at the boundary

**Context.** Series need consistent period labels across SQLite and PostgreSQL, and
unbounded ranges can ask for a million points.

**Decision.** Queries group by `func.date()` (UTC day); day keys are folded to ISO weeks
(Monday-start, `2026-W02`) and `YYYY-MM` months in Python, so bucket boundaries come from
one implementation, not per-dialect SQL. Ranges are inclusive `[from, to]`, buckets
half-open; a missing period is an explicit `0` for flows. Defaults: last 90 days; hard
limits `MAX_POINTS = 400` and `MAX_RANGE_DAYS = 1830`, both rejected with **422** and an
actionable message *before* any query runs; the comparison period is the equal-length
range immediately before. Rounding happens only at the API boundary, by unit: currency
2 dp, ratio 4 dp, counts whole.

**Consequences.**

- The same range always produces the same labels and values on any supported database.
- Statistics (`describe`, percentiles) run on the returned points, so the numbers in a
  response always match the points in that same response.
- Frontends and tests can assert exact values (see `test_analytics_api.py`'s hand-computed
  expectations) instead of tolerances.

---

## ADR-016 — Reports export as CSV from the API, never as XLSX

**Context.** Phase 4 requires report export that reflects the active filters. Spreadsheet
writers are third-party dependencies, and downloads without an external service must be
served by the API we already have.

**Decision.** `GET /{ws}/analytics/export` streams **CSV** (`text/csv` + attachment
header) for `report=scorecard | pnl | series`, parameterised by the same
`from/to/granularity/metric` filters the UI uses. The exporter reuses `build_scorecard`, the
P&L builders and `EvaluationContext.run`, so exported numbers are byte-identical to the
rendered ones. Unknown reports and a missing `metric` for `series` return 422 with an
actionable message.

**Consequences.**

- Zero new dependencies; CSV opens in Excel/Sheets/Numbers.
- One code path for "what the user sees" and "what the user downloads" — no second
  reporting implementation can drift.
- `.xlsx` export stays explicitly out of scope until a dependency policy change allows a
  writer library.

---

## ADR-017 — B2B MRR waterfall from subscription windows

**Context.** ADR-014 defers replaying `subscriptions.changes` history, but Phase 4 must show
`beginning → new − churned → ending` MRR honestly, including churned revenue.

**Decision.** Each non-trial subscription with a `started_on` is a window
`(started_on, ended_on, mrr_amount)` at its stored `mrr_amount`. For a range:
`beginning = Σ live at start`, `new = Σ started in range`, `churned = Σ ended in range`,
`ending = Σ live at end`, `arr = ending × 12`. Trial subscriptions are excluded everywhere.

**Consequences.**

- The waterfall reconciles by construction (`beginning + new − churned = ending`) because
  every window appears on exactly the rows it belongs to — asserted in
  `test_business_api.py`.
- Upgrade/downgrade deltas inside a subscription's life are not represented; when they
  matter, replay `subscriptions.changes` and replace the window values (still open).
- Ranked MRR concentration (`mrr-by-account`) uses the same live-at-end definition, so the
  table's total equals the waterfall's `ending_mrr`.

---

## ADR-018 — RFM scores are min–max normalised within the range, and say so

**Context.** RFM needs 1–5 scores, but quintiles need a population: with a handful of
buyers (or a single one) rank-based quintiles collapse, and fixed absolute thresholds
pretend one scale fits every business.

**Decision.** Each dimension (recency in days, frequency, monetary) is min–max
normalised across the buyers **in the selected range** to 1–5:
`1 + floor(4 × ratio)` with recency inverted (fewer days = better); a flat distribution
scores the midpoint 3. The raw `recency_days` / `frequency` / `monetary` values are
returned next to the scores, and segment labels are derived from the scores by documented
first-match rules (`champions → loyal → new → at_risk → hibernating`).

**Consequences.**

- One buyer, or twenty buyers with identical counts, still get sane scores (3,3,3)
  instead of a fake 5.
- Scores are *relative to the range*: the same customer can be a champion in a slow month
  and merely loyal in a busy one — which is what quintile-style RFM means anyway.
- The raw columns in the response keep every label auditable, so nothing is hidden behind
  a segment name.

---

## ADR-019 — Historical value only: CLV is a ratio, CAC is an honest null

**Context.** Phase 5 promises "customer lifetime value and acquisition cost". Predictive
CLV belongs to Phase 8 (forecasting), and DUO has no marketing-spend table to divide by.

**Decision.** `customer-value` returns **historical** facts: `revenue_per_customer`
(= revenue ÷ paying customers in the range, labelled the CLV proxy), repeat rate,
orders-per-customer and mean lifespan. `cac` is always `null` with a `note` explaining
that no spend data exists; the UI renders "Not tracked" with that reason.

**Consequences.**

- No fabricated unit economics: a missing input produces an explicit gap, never a
  plausible-looking number (consistent with ADR-004's honest states).
- When spend data is imported later, `cac` fills in without changing the contract.
- Phase 8 can add `predicted_clv` beside the historical value without touching it.

---

## ADR-020 — `category` is a line-level breakdown only

**Context.** ADR-014 defers a `category` breakdown because the answer is ambiguous:
revenue and orders are measured on the *order*, while categories live on the *product*
via the order line. An order spanning two categories cannot be attributed to either
without either double counting (order metrics) or inventing an allocation rule (money
that includes tax, shipping and discounts the lines do not carry).

**Decision.** `category` ships as a B2C dimension for **line-level metrics only** —
today `units_sold` alone, whose value (`Σ transaction_items.quantity`) lives entirely on
the joined lines, so the split is exact and reconciles with the undivided total. The
engine only adds the `products` join when the caller already joined `transaction_items`
(`_order_dimension("category")`), which is precisely why no order-level metric can reach
it. Requesting `category` for an order-level metric is a 422 listing the dimensions that
metric *does* support; a dimension outside the model's list is a 422 as before.

**Consequences.**

- `units_sold?breakdown=category` sums to the plain `units_sold` total by construction —
  a breakdown can never disagree with the headline number.
- Order-level money metrics keep their honest `channel` / `country` splits; no silent
  per-line allocation rule is invented for revenue, so the P&L and the scorecard stay
  reconciled (ADR-017).
- If a future line-level money metric appears (one whose line values sum exactly to the
  order value), it inherits `category` for free through the same registry field.

---

## ADR-021 — Sentiment is scored locally, and gaps say where their evidence came from

**Context.** Phase 7 promises "local sentiment analysis of imported reviews" and
"clear separation of imported evidence vs. manual assumptions". Any hosted sentiment API
would be a paid/external dependency (forbidden), and a black-box ML model would be
untestable here; meanwhile competitor data arrives from mixed sources that must never
look equally trustworthy.

**Decision.**

- **Scoring:** a deterministic lexicon + rule scorer in `app.services.sentiment`
  (stdlib only). Sentiment words contribute ±1, modified by the two preceding tokens
  (intensifier ×1.5, diminisher ×0.5, negator flips); the score is
  `Σ contribution ÷ Σ |modifier|` clamped to `[-1, 1]`, with labels at `±0.1` and
  keyword themes. Same text ⇒ same score, so every test is a hand computation.
- **Evidence:** `evidence_source` (`manual` / `import` / `public_data`) is stored on
  competitors, products, prices and reviews, returned on every row, and tallied in the
  competitors response. The UI renders a badge per row — imported evidence is never
  presented as a finding, and a manual guess is never presented as evidence.
- **Gap scoring:** `opportunity = 0.6·competitor_coverage + 0.4·review_demand`, where
  coverage is the share of *distinct competitors* offering a feature we do not ship and
  demand is the share of reviews mentioning that key. With no reviews, `demand` is
  `null` (never `0`) and the score rests on coverage alone — the response says so.

**Consequences.**

- No external calls, no downloads, no fabricated precision: the scorer's limits are the
  documented lexicon, and the UI labels the analysis as local.
- Evidence provenance travels with the data through import, API and UI, so a reader can
  always distinguish what was measured from what was assumed.
- The same scorer is reused by any future review ingestion (Data Studio kind) without
  changing stored columns.

---

## ADR-022 - Predictive models are local, validated, and refuse when thin

**Context.** Phase 8 promises forecasting, anomaly detection and churn risk "with
validation" without paid APIs or downloads. Hosted forecasting/ML services are
forbidden, and a heavyweight ML library would be a dependency we cannot justify for
three small estimators. The trap to avoid is fabricating confidence: a model trained
and scored on the same rows reports an error it never actually made.

**Decision.**

- **Forecasting:** ordinary least-squares trend on period index in
  `app.services.predictive`, validated with a **time-aware holdout** - the last 20 %
  of periods (minimum 2) is excluded from the fit, and `mae` / `rmse` / `mape` are
  computed on that holdout only. Prediction intervals are `1.96 * sigma` around the
  projection, where sigma is the holdout residual spread. Fewer than 6 periods is a
  422 with an actionable message (ADR-004); fewer than 12 sets `small_dataset: true`.
- **Anomaly detection:** Iglewicz-Hoaglin modified z-scores,
  `0.6745 * (x - median) / MAD`, flagged above 3.5. When `MAD = 0` the score is
  undefined: equal points report `0.0` and a deviating point is flagged with a `null`
  z-score rather than a made-up number.
- **Churn risk:** a transparent heuristic, `0.5 * recency + 0.3 * frequency +
  0.2 * cadence` (recency = days since last paid order / 90 capped at 1, frequency =
  `1 - min(1, orders / 5)`, cadence = mean order gap / 60 capped at 1, 0 for a single
  order), labelled high >= 0.6, medium >= 0.35. Every component is returned next to
  the score. There are no outcome labels in DUO, so the run records
  `no_labels: true` and no precision/recall is invented (B2C only; B2B workspaces get
  404 with an explanation).
- **Registry:** `POST /{ws}/models/{key}/train` upserts `ModelRegistry` and appends a
  `ModelRun` (version + 1) carrying metrics, limitations, train/test row counts and
  the validation strategy, then persists the run's `Prediction` rows. Runs are
  auditable; the detail endpoint returns the latest run's predictions.

**Consequences.**

- Every number reports how it was validated: holdout error, threshold, weights or the
  explicit absence of labels - the UI surfaces these strings verbatim.
- Thin datasets are refused (422) or flagged (`small_dataset`), never silently
  over-fit; a flat series survives anomaly detection with honest `z = 0` / `null`.
- Three dependency-free estimators are unit-tested against hand-computed expectations;
  swapping in a real ML stack later would only replace the estimator bodies, not the
  registry, schemas or UI contracts.

---

## ADR-023 - Prioritisation maths is recomputed on write, and evidence is resolved not asserted

**Context.** Phase 9 needs RICE scoring, an impact/effort matrix, post-release monitoring
and A/B statistics. A stored score that a user could hand-edit drifts from its inputs;
"evidence-linked" priorities can quietly become decoration; and significance claims without
a real calculation are fake precision.

**Decision.**

- **RICE is recomputed on every write** by `app.services.scoring.rice`
  (`(reach x impact x confidence) / effort`, 4 dp). Impossible inputs — reach < 0,
  impact <= 0, confidence outside (0, 1], effort <= 0 — are refused with 422 instead of
  silently defaulted, so `rice_score` always equals the formula printed in the response.
- **Evidence is resolved, not asserted.** Each backlog item stores `source` +
  `evidence_ref`; the API checks the ref against the metric registry (`analytics`),
  the recommendation table (`decision`) and tracked/competitor feature keys (`market`),
  returning a human label when it resolves and `resolved: false` with the failed ref
  when it does not. `manual` is labelled an assumption verbatim.
- **Post-release monitoring** uses two new columns (`feature_key`, `released_on`,
  migration `c4f8a21d9b52`) and measures real `feature_events` in
  `[max(released_on, from), to]`: distinct users, uses, and
  `adoption = users / active subjects`. Untracked releases return `usage: null` with an
  explanation — a missing tracker is stated, never rendered as zero usage.
- **Experiment statistics are local maths**: lift (absolute rate difference) and a pooled
  two-proportion z-test with `p = erfc(|z| / sqrt(2))` from the standard library.
  The first recorded variant is the control; editing the control recomputes every other
  arm; an arm with no sample reports `p_value: null` (never 0 or 1) and cannot be
  significant; significance is `p < 0.05`.
- **Quadrants are relative**: quick win / big bet / fill-in / time sink split at the
  median effort and median impact of the *current* backlog, and the response says so —
  no hidden absolute thresholds.

**Consequences.**

- Any displayed score can be reproduced by the reader from the displayed inputs; tests
  assert hand-computed values (800, 12.5, lift 0.1 / -0.1) rather than snapshots.
- "Linked to evidence" means a checked reference with a resolvable label, or an honest
  gap — Decision Intelligence (Phase 10) consumes the same refs.
- Significance claims are only as good as the recorded sample sizes; the UI shows n,
  lift and p together so a reader can judge, and no sequential-testing claim is made.

## ADR-024 - Decision Intelligence is deterministic rules with a gated lifecycle, not an LLM

**Context.** Phase 10 must deliver "evidence-backed recommendations with outcome
tracking" without paid LLM APIs. Advice that cannot be reproduced from the rows, a
status anyone can jump straight to `outcome_measured`, and usefulness statistics that
count silence as success would all be fake intelligence.

**Decision.**

- **Four published rules, no models.** `app.services.rules` fires `revenue_decline`
  (growth against the equal-length previous period <= -10 %), `revenue_growth`
  (>= +20 %), `metric_anomaly` (modified z-score > 3.5, reusing ADR-022) and
  `churn_risk` (>= 1 B2C buyer scoring >= 0.6 on the ADR-022 heuristic). With no
  comparable previous period the trend rules stay silent instead of inventing a 0 %
  change. B2B skips `churn_risk` (account health covers subscription churn) and every
  scan response lists exactly which rules ran.
- **Priority bands are constants**: decline <= -25 % -> `critical`, else `high`;
  growth >= +50 % -> `high`, else `medium`; an anomaly dip -> `high`, a spike ->
  `medium`; >= 3 at-risk buyers -> `critical`, else `high`. Confidence is a fixed
  per-rule **evidence strength** (0.9 / 0.8 / 0.7 / 0.75), never presented as the
  probability that the advice is right.
- **Scans are idempotent**: a rule whose recommendation is still open (detected,
  reviewed, accepted, implemented) is skipped and counted; a rejected or
  outcome-measured rule may fire again with fresh evidence. Re-running a scan never
  duplicates advice.
- **The lifecycle is enforced server-side**: `detected -> reviewed -> accepted ->
  implemented`, with `rejected` reachable from any pre-implementation state and the
  terminal states (`rejected`, `outcome_measured`) refusing every move with 422 plus
  the allowed list. `implemented -> outcome_measured` is deliberately absent from PATCH:
  that move happens only by POSTing an outcome, so a "measured" state can never be
  claimed without a measurement. Outcomes are refused before implementation, and
  `metric_before` / `metric_after` must arrive together or not at all, so a delta is
  never half a comparison.
- **Outcome stats never guess**: `was_useful: null` stays `null`, `usefulness_rate` is
  computed only over explicitly rated outcomes (`null` when none are rated), and
  `avg_metric_delta` averages only pairs where both values were recorded.

**Consequences.**

- Every finding is reproducible from the published thresholds and the stored rows;
  tests assert hand-computed numbers (-50 % growth, z = 269.8, churn risk 0.7344,
  outcome delta 15) rather than snapshots.
- No migration was needed: the phase reuses the Phase 1 `recommendations` and
  `recommendation_outcomes` tables, so the migration chain is unchanged.
- The *module* placeholder retires with this phase: all eight modules ship, and the
  navigation test asserts real content instead of a pending state. ADR-004's honest-state
  principle still governs data gaps (missing baselines, unrated outcomes, thin ranges).
- Rule thresholds are code, not configuration; per-workspace tuning is deferred until a
  rescan can still be explained to a reader.

## ADR-025 - List endpoints load children eagerly, and query count must be scale-independent

**Context.** With every module shipped, the remaining risk is silent degradation:
several list endpoints loaded child rows lazily (stories, outcomes, runs, results)
and resolved evidence per item, issuing one extra SQL statement per row. A 5-row
demo looks fine; a 5,000-row workspace does not. Phase 3 already flagged
performance as a Phase 11 concern.

**Decision.**

- **Eager-load children on every list**: `selectinload` for
  `FeatureRequest.user_stories`, `Recommendation.outcomes`, `ModelRegistry.runs`
  and `Experiment.results`, so one list request is a fixed number of statements
  regardless of row count.
- **Resolve evidence from one shared cache.** Backlog lists build a single
  `EvidenceCache` (recommendation titles, tracked feature keys, rival-shipped
  feature keys - 3 bulk queries) when, and only when, a `decision`/`market` ref
  needs it; single-item endpoints build the same cache lazily. Resolved labels
  are unchanged - the cache is a transport optimisation, not a behaviour change.
- **Query count is the tested contract.** `tests/test_performance.py` counts SQL
  statements per request, grows each table tenfold and asserts the counts are
  **equal** (a rising count is an N+1 regression) and within an absolute budget
  of 12 statements. Behaviour tests assert the payload is still complete at the
  larger size, so the budget cannot be met by returning less.

**Consequences.**

- Every list endpoint now runs O(1) statements in the number of rows; the
  integration test proves the eager loads did not change any response.
- The budget is deliberately generous (auth + workspace resolution + counts
  already cost a handful) - it exists to catch per-row growth, not to pin an
  exact count that would break on innocent constant additions.
- Payload size is explicitly *not* covered: series remain capped at 400 JSON
  points (ADR-015) and no streaming or caching layer exists yet.
