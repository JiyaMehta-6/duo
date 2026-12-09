# DUO sample and generated data

This directory holds the data used by DUO.

| Path            | Contents                                                                  | Committed |
| --------------- | ------------------------------------------------------------------------- | --------- |
| `sample/b2b/`   | Synthetic SaaS dataset: accounts, contacts, subscriptions, feature usage, events | Phase 1 |
| `sample/b2c/`   | Synthetic e-commerce dataset: products, customers, orders, order items, events | Phase 1 |
| `generated/`    | Locally generated artefacts (model outputs, exports)                      | No (git-ignored) |
| `duo.db`        | Default SQLite database created by Alembic migrations                     | No (git-ignored) |

## Regenerating

Both datasets are produced by `scripts/seed/` with fixed random seeds, so they are fully
deterministic:

```bash
uv run python -m scripts.seed          # seed if empty (idempotent)
uv run python -m scripts.seed --reset  # drop everything and regenerate
make seed / make reset-demo            # aliases
```

A full seed writes **69,891 dataset rows** into `duo.db` and **10 CSV files (69,639 rows)**
into `sample/`.

| Workspace | Model | Rows |
|-----------|-------|------|
| Northwind Goods | B2C | 45,746 — 240 products, 3,000 customers, 4,449 orders, 8,250 line items, 240 inventory records, 29,567 events over 18 months |
| Helios Analytics | B2B | 24,145 — 220 accounts, 339 contacts, 220 subscriptions, 12 features, 10,605 feature-usage rows, 12,749 events over 24 months |

`sample/b2c/events.csv` and `sample/b2b/events.csv` are the largest files (2.0 MB and 0.9 MB);
they exist so Data Studio (Phase 2) has realistic volumes to import.

## Why the data has patterns in it

The generator deliberately encodes relationships that later phases must be able to discover,
rather than emitting independent random columns:

- **B2C** — acquisition channel predicts retention: referral and email customers repurchase far
  more often than paid-social customers; categories carry different margins.
- **B2B** — adoption drives churn: low-adoption accounts churn roughly 3× more than
  high-adoption ones, and high-adoption accounts generate expansion revenue.

`backend/tests/test_seed.py` asserts both correlations, plus referential integrity and
workspace scoping, so the patterns cannot silently disappear.

## Important

- All sample datasets are **synthetic**. They are generated locally by scripts in
  `scripts/seed/` with fixed seeds and contain no real personal data.
- Demo accounts use the reserved `.example` RFC 2606 TLD, so they can never resolve to a real
  mailbox (ADR-008).
- Sample data exists only to make the application demonstrable immediately after installation;
  it is clearly labelled as synthetic inside the application (`workspaces.is_demo`,
  `events.source = 'synthetic'`).
- Dataset schema documentation lives in `docs/database/` (added alongside Phase 2).
