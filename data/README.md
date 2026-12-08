# DUO sample and generated data

This directory holds the data used by DUO.

| Path          | Contents                                                        | Committed |
| ------------- | --------------------------------------------------------------- | --------- |
| `sample/b2b/` | Synthetic SaaS company dataset (accounts, subscriptions, usage) | Phase 1   |
| `sample/b2c/` | Synthetic e-commerce dataset (customers, orders, products)      | Phase 1   |
| `generated/`  | Locally generated artefacts (model outputs, exports)            | No (git-ignored) |
| `duo.db`      | Default SQLite database created by Alembic migrations           | No (git-ignored) |

## Important

- All sample datasets are **synthetic**. They are generated locally by scripts in
  `scripts/seed/` and contain no real personal data.
- Sample data exists only to make the application demonstrable immediately after
  installation; it is clearly labelled as synthetic inside the application.
- See `docs/` for dataset schema documentation and known limitations (added in Phase 1).
