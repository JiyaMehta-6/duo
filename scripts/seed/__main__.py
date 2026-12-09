"""Seed (or reset) DUO with synthetic demo data.

Usage:
    uv run python -m scripts.seed            # seed if empty
    uv run python -m scripts.seed --reset    # wipe and regenerate everything

Creates:
    - two demo users (owner + analyst)
    - a B2C e-commerce workspace with ~18 months of orders/events
    - a B2B SaaS workspace with ~24 months of accounts/subscriptions/usage
    - CSV copies of both datasets under data/sample/ for Data Studio imports

All data is SYNTHETIC and generated locally with fixed seeds.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from random import Random

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import BusinessModel, MemberRole, Workspace, WorkspaceMember  # noqa: E402
from scripts.seed.data import generate_b2b, generate_b2c  # noqa: E402
from scripts.seed.load import (  # noqa: E402
    create_demo_workspace,
    ensure_demo_users,
    ensure_profiles,
    export_sample_csvs,
    seed_b2b,
    seed_b2c,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed DUO with synthetic demo data")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop all tables and regenerate the demo environment from scratch",
    )
    args = parser.parse_args(argv)

    if args.reset:
        print("Resetting database (dropping all tables)…")
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    db = SessionLocal()
    try:
        existing = db.scalar(select(Workspace).where(Workspace.is_demo.is_(True)))
        if existing is not None and not args.reset:
            print("Demo data already present - nothing to do.")
            print("Use `uv run python -m scripts.seed --reset` to regenerate it.")
            return 0

        print("Creating demo users and workspaces…")
        owner, analyst = ensure_demo_users(db)

        b2c = create_demo_workspace(
            db,
            owner,
            name="Northwind Goods",
            business_model=BusinessModel.B2C,
            slug="northwind-goods",
            description="Synthetic D2C e-commerce store (B2C demo workspace).",
        )
        b2b = create_demo_workspace(
            db,
            owner,
            name="Helios Analytics",
            business_model=BusinessModel.B2B,
            slug="helios-analytics",
            description="Synthetic B2B SaaS company (B2B demo workspace).",
        )
        db.add(WorkspaceMember(workspace_id=b2c.id, user_id=analyst.id, role=MemberRole.ANALYST))
        db.add(WorkspaceMember(workspace_id=b2b.id, user_id=analyst.id, role=MemberRole.VIEWER))
        ensure_profiles(db, b2c, b2b)
        db.flush()

        today = date.today()
        print("Generating B2C e-commerce dataset (seed=42)…")
        data_b2c = generate_b2c(rng=Random(42), today=today, n_products=240, n_customers=3000)
        counts_b2c = seed_b2c(db, b2c, data_b2c)

        print("Generating B2B SaaS dataset (seed=7)…")
        data_b2b = generate_b2b(rng=Random(7), today=today, n_accounts=220)
        counts_b2b = seed_b2b(db, b2b, data_b2b)

        db.commit()
        print("Exporting sample CSVs to data/sample/…")
        csv_counts = export_sample_csvs(data_b2c, data_b2b)
    finally:
        db.close()

    print("\nSeeding complete.")
    print("  B2C workspace 'Northwind Goods':")
    for key, value in counts_b2c.items():
        print(f"    {key:<18} {value:>7,}")
    print("  B2B workspace 'Helios Analytics':")
    for key, value in counts_b2b.items():
        print(f"    {key:<18} {value:>7,}")
    print(f"  CSV files written:  {len(csv_counts)} ({sum(csv_counts.values()):,} rows)")
    print("\nSign in with:")
    print("  duo@demo.example      / duo-demo-1234   (owner of both workspaces)")
    print("  analyst@demo.example  / duo-demo-1234   (analyst on B2C, viewer on B2B)")
    print("\nAll data is synthetic. Regenerate with: uv run python -m scripts.seed --reset")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
