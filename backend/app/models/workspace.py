"""Workspaces, membership/roles and business profiles."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow
from app.models.enums import BusinessModel, MemberRole
from app.models.user import User


class Workspace(Base, TimestampMixin):
    """An isolated container for one company's data.

    `business_model` decides which metrics, schemas and dashboards apply
    (B2B vs B2C). Users never see another workspace's records.
    """

    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    business_model: Mapped[BusinessModel] = mapped_column(
        String(8), nullable=False, default=BusinessModel.B2C
    )
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, doc="True for seeded synthetic workspaces"
    )
    created_by_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    members: Mapped[list[WorkspaceMember]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    business_profile: Mapped[BusinessProfile | None] = relationship(
        back_populates="workspace", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def is_b2b(self) -> bool:
        return self.business_model == BusinessModel.B2B

    @property
    def is_b2c(self) -> bool:
        return self.business_model == BusinessModel.B2C


class WorkspaceMember(Base):
    """Role of a user inside a workspace (RBAC source of truth)."""

    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_member_workspace_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[MemberRole] = mapped_column(
        String(16), nullable=False, default=MemberRole.VIEWER
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    workspace: Mapped[Workspace] = relationship(back_populates="members")
    user: Mapped[User] = relationship(lazy="joined")

    @property
    def is_owner(self) -> bool:
        return self.role == MemberRole.OWNER


class BusinessProfile(Base, TimestampMixin):
    """Company-level configuration for a workspace.

    Common fields apply to both models; `config` holds business-model-specific
    settings (e.g. B2B sales cycle, B2C primary channel) so the two models stay
    explicit instead of being forced into one shape.
    """

    __tablename__ = "business_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    legal_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    website: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="")
    founded_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Business-model specific settings, e.g.:
    #   B2B: {"sales_cycle_days": 45, "target_nrr": 110}
    #   B2C: {"primary_channel": "paid_social", "target_repeat_rate": 0.35}
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    workspace: Mapped[Workspace] = relationship(back_populates="business_profile")
