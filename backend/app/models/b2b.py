"""B2B domain: accounts, contacts and subscriptions (SaaS)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin
from app.models.enums import AccountStatus, SubscriptionStatus

MONEY = Numeric(14, 2)


class Account(Base, TimestampMixin, WorkspaceScopedMixin):
    """A B2B customer organisation (never mixed with B2C `customers`)."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    industry: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="")
    segment: Mapped[str] = mapped_column(String(24), nullable=False, default="smb")
    status: Mapped[AccountStatus] = mapped_column(
        String(16), nullable=False, default=AccountStatus.PROSPECT
    )
    acquired_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    churned_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Source signals for health scoring (kept raw; scores are computed)
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    contacts: Mapped[list[Contact]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    subscriptions: Mapped[list[Subscription]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class Contact(Base):
    """Person working at a B2B account."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    first_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    last_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    is_primary: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    account: Mapped[Account] = relationship(back_populates="contacts")


class Subscription(Base, TimestampMixin, WorkspaceScopedMixin):
    """A contract/subscription of a B2B account - source of MRR/ARR."""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan: Mapped[str] = mapped_column(String(40), nullable=False, default="standard")
    billing_period: Mapped[str] = mapped_column(
        String(16), nullable=False, default="monthly", doc="monthly | annual"
    )
    mrr_amount: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    seats: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[SubscriptionStatus] = mapped_column(
        String(16), nullable=False, default=SubscriptionStatus.TRIAL
    )
    started_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewal_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ended_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Expansion/contraction history: [{"date": ..., "mrr": ..., "reason": ...}]
    changes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    account: Mapped[Account] = relationship(back_populates="subscriptions")
