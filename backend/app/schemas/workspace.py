"""Workspace, membership and business profile schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import BusinessModel, MemberRole


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    business_model: BusinessModel
    description: str = Field(default="", max_length=2000)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    business_model: BusinessModel
    slug: str
    description: str
    is_demo: bool
    created_at: datetime


class WorkspaceWithRole(WorkspaceOut):
    """Workspace as seen by the current user (drives the workspace switcher)."""

    role: MemberRole


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    role: MemberRole
    created_at: datetime
    email: EmailStr
    full_name: str


class MemberAdd(BaseModel):
    email: EmailStr
    role: MemberRole = MemberRole.VIEWER


class MemberUpdate(BaseModel):
    role: MemberRole


class BusinessProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    legal_name: str
    industry: str
    website: str
    currency: str
    timezone: str
    country: str
    founded_year: int | None
    config: dict


class BusinessProfileUpdate(BaseModel):
    legal_name: str | None = Field(default=None, max_length=160)
    industry: str | None = Field(default=None, max_length=80)
    website: str | None = Field(default=None, max_length=255)
    currency: str | None = Field(default=None, max_length=8)
    timezone: str | None = Field(default=None, max_length=64)
    country: str | None = Field(default=None, max_length=2)
    founded_year: int | None = None
    config: dict | None = None
