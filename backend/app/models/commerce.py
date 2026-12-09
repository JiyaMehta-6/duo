"""B2C commerce domain: customers, products, orders and order lines.

These tables exist only for B2C workspaces. B2B uses `accounts`,
`contacts` and `subscriptions` instead - the two models are never merged
into one generic table.
"""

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
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, WorkspaceScopedMixin
from app.models.enums import TransactionStatus

# Numeric precision: money stored with 2 decimal places.
MONEY = Numeric(14, 2)


class Customer(Base, TimestampMixin, WorkspaceScopedMixin):
    """An end consumer in a B2C workspace."""

    __tablename__ = "customers"
    __table_args__ = ()

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    first_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    last_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="")
    # Marketing attribution
    acquisition_channel: Mapped[str] = mapped_column(String(40), nullable=False, default="organic")
    acquisition_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    # Free-form profile data (preferences, notes) for journey analysis
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    orders: Mapped[list[Transaction]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )


class Product(Base, TimestampMixin, WorkspaceScopedMixin):
    """A sellable product in a B2C workspace."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="uncategorised")
    subcategory: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    price: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    unit_cost: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    launched_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    attributes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class Transaction(Base, TimestampMixin, WorkspaceScopedMixin):
    """A customer order (B2C). Money flows are derived from these rows."""

    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ordered_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    status: Mapped[TransactionStatus] = mapped_column(
        String(16), nullable=False, default=TransactionStatus.PAID
    )
    channel: Mapped[str] = mapped_column(String(40), nullable=False, default="web")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    subtotal: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    discount: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    tax: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    total: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    # COGS of the order - drives product profitability reporting
    cost_total: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    items: Mapped[list[TransactionItem]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )

    customer: Mapped[Customer] = relationship(lazy="joined")


class TransactionItem(Base):
    """Line item of an order."""

    __tablename__ = "transaction_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    unit_cost: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)
    line_total: Mapped[object] = mapped_column(MONEY, nullable=False, default=0)

    transaction: Mapped[Transaction] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(lazy="joined")


class InventoryRecord(Base, WorkspaceScopedMixin):
    """Inventory position per product (B2C)."""

    __tablename__ = "inventory_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reorder_point: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
