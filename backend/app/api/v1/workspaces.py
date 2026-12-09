"""Workspace endpoints: creation, switching, membership and business profile."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, DbSession, WorkspaceContext, workspace_access
from app.core.audit import log_audit
from app.core.constants import role_at_least
from app.models import (
    BusinessProfile,
    MemberRole,
    User,
    Workspace,
    WorkspaceMember,
)
from app.schemas import (
    BusinessProfileOut,
    BusinessProfileUpdate,
    MemberAdd,
    MemberOut,
    MemberUpdate,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
    WorkspaceWithRole,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _slugify(name: str) -> str:
    """URL-safe slug; uniqueness is guaranteed by the caller."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:100] or "workspace"


def _unique_slug(db: DbSession, name: str) -> str:
    base = _slugify(name)
    candidate = base
    suffix = 1
    while db.scalar(select(Workspace.id).where(Workspace.slug == candidate)) is not None:
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


def _count_owners(db: DbSession, workspace_id: int) -> int:
    return len(
        db.scalars(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.role == MemberRole.OWNER,
            )
        ).all()
    )


@router.get("", response_model=list[WorkspaceWithRole])
def list_workspaces(db: DbSession, user: CurrentUser) -> list[WorkspaceWithRole]:
    """All workspaces the current user belongs to (drives the switcher)."""
    rows = db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.created_at)
    ).all()
    return [
        WorkspaceWithRole(**WorkspaceOut.model_validate(ws).model_dump(), role=role)
        for ws, role in rows
    ]


@router.post("", response_model=WorkspaceWithRole, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate, db: DbSession, user: CurrentUser
) -> WorkspaceWithRole:
    """Create a workspace (creator becomes its owner) with a business profile."""
    workspace = Workspace(
        name=payload.name.strip(),
        business_model=payload.business_model,
        description=payload.description.strip(),
        slug=_unique_slug(db, payload.name),
        created_by_id=user.id,
    )
    db.add(workspace)
    db.flush()

    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=MemberRole.OWNER))
    db.add(
        BusinessProfile(
            workspace_id=workspace.id,
            config=_default_profile_config(payload.business_model.value),
        )
    )
    log_audit(
        db,
        action="workspace.create",
        user_id=user.id,
        workspace_id=workspace.id,
        entity_type="workspace",
        entity_id=workspace.id,
        details={"business_model": payload.business_model.value},
        message=f"Workspace '{workspace.name}' created",
    )
    db.commit()
    db.refresh(workspace)
    return WorkspaceWithRole(
        **WorkspaceOut.model_validate(workspace).model_dump(), role=MemberRole.OWNER
    )


def _default_profile_config(business_model: str) -> dict:
    if business_model == "b2b":
        return {"sales_cycle_days": 45, "target_nrr": 110, "target_gross_retention": 90}
    return {"target_repeat_rate": 0.35, "target_aov_growth": 0.05}


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.VIEWER))],
) -> WorkspaceOut:
    """Read one workspace (membership required)."""
    return WorkspaceOut.model_validate(ctx.workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(
    payload: WorkspaceUpdate,
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.ADMIN))],
    db: DbSession,
) -> WorkspaceOut:
    """Rename or re-describe a workspace (admin/owner only)."""
    if payload.name is not None:
        ctx.workspace.name = payload.name.strip()
    if payload.description is not None:
        ctx.workspace.description = payload.description.strip()
    log_audit(
        db,
        action="workspace.update",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="workspace",
        entity_id=ctx.workspace_id,
        message="Workspace details updated",
    )
    db.commit()
    db.refresh(ctx.workspace)
    return WorkspaceOut.model_validate(ctx.workspace)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.OWNER))],
    db: DbSession,
) -> None:
    """Delete a workspace and everything inside it (owner only, cascades)."""
    name = ctx.workspace.name
    db.execute(delete(Workspace).where(Workspace.id == ctx.workspace_id))
    # Audit entry survives (workspace_id set to NULL by cascade is not possible
    # on a deleted row, so record it without a workspace reference).
    log_audit(
        db,
        action="workspace.delete",
        user_id=ctx.user_id,
        entity_type="workspace",
        entity_id=ctx.workspace_id,
        message=f"Workspace '{name}' deleted",
    )
    db.commit()


# ---------------------------------------------------------------- membership


@router.get("/{workspace_id}/members", response_model=list[MemberOut])
def list_members(
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.VIEWER))],
    db: DbSession,
) -> list[MemberOut]:
    """List workspace members with their roles."""
    rows = db.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == ctx.workspace_id)
        .order_by(WorkspaceMember.created_at)
    ).all()
    return [
        MemberOut(
            id=member.id,
            user_id=member.user_id,
            role=member.role,
            created_at=member.created_at,
            email=user.email,
            full_name=user.full_name,
        )
        for member, user in rows
    ]


@router.post(
    "/{workspace_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED
)
def add_member(
    payload: MemberAdd,
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.ADMIN))],
    db: DbSession,
) -> MemberOut:
    """Add an existing user to the workspace by email (admin/owner only)."""
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise HTTPException(status_code=404, detail="No account with that email exists")

    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ctx.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="That user is already a member")

    # Only an owner may grant the owner role.
    if payload.role == MemberRole.OWNER and ctx.role != MemberRole.OWNER:
        raise HTTPException(status_code=403, detail="Only an owner can grant the owner role")

    member = WorkspaceMember(
        workspace_id=ctx.workspace_id, user_id=user.id, role=payload.role
    )
    db.add(member)
    log_audit(
        db,
        action="member.add",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="workspace_member",
        entity_id=user.id,
        details={"role": payload.role.value, "email": email},
        message=f"{email} added as {payload.role.value}",
    )
    db.commit()
    db.refresh(member)
    return MemberOut(
        id=member.id,
        user_id=member.user_id,
        role=member.role,
        created_at=member.created_at,
        email=user.email,
        full_name=user.full_name,
    )


@router.patch("/{workspace_id}/members/{member_id}", response_model=MemberOut)
def update_member(
    payload: MemberUpdate,
    member_id: int,
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.ADMIN))],
    db: DbSession,
) -> MemberOut:
    """Change a member's role (owner role changes require the owner)."""
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == ctx.workspace_id,
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    if payload.role == MemberRole.OWNER and ctx.role != MemberRole.OWNER:
        raise HTTPException(status_code=403, detail="Only an owner can grant the owner role")

    if (
        member.role == MemberRole.OWNER
        and payload.role != MemberRole.OWNER
        and _count_owners(db, ctx.workspace_id) <= 1
    ):
        raise HTTPException(status_code=409, detail="A workspace must keep at least one owner")

    member.role = payload.role
    log_audit(
        db,
        action="member.update",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="workspace_member",
        entity_id=member.id,
        details={"role": payload.role.value},
        message=f"Member role changed to {payload.role.value}",
    )
    db.commit()
    db.refresh(member)
    user = db.get(User, member.user_id)
    assert user is not None
    return MemberOut(
        id=member.id,
        user_id=member.user_id,
        role=member.role,
        created_at=member.created_at,
        email=user.email,
        full_name=user.full_name,
    )


@router.delete("/{workspace_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    member_id: int,
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.VIEWER))],
    db: DbSession,
) -> None:
    """Remove a member (admin/owner) or leave the workspace yourself (any role)."""
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == ctx.workspace_id,
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    is_self_leave = member.user_id == ctx.user_id
    if not is_self_leave and not role_at_least(ctx.role, MemberRole.ADMIN):
        raise HTTPException(
            status_code=403, detail="This action requires the 'admin' role or higher"
        )
    if not is_self_leave and member.role == MemberRole.OWNER and ctx.role == MemberRole.ADMIN:
        raise HTTPException(status_code=403, detail="An admin cannot remove the owner")
    if member.role == MemberRole.OWNER and _count_owners(db, ctx.workspace_id) <= 1:
        raise HTTPException(status_code=409, detail="A workspace must keep at least one owner")

    db.delete(member)
    log_audit(
        db,
        action="member.remove",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="workspace_member",
        entity_id=member.id,
        details={"left": is_self_leave},
        message="Member removed" if not is_self_leave else "Member left the workspace",
    )
    db.commit()


# ------------------------------------------------------------ business profile


@router.get("/{workspace_id}/profile", response_model=BusinessProfileOut)
def get_profile(
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.VIEWER))],
    db: DbSession,
) -> BusinessProfileOut:
    """Read the workspace's business profile."""
    profile = db.scalar(
        select(BusinessProfile).where(BusinessProfile.workspace_id == ctx.workspace_id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Business profile not found")
    return BusinessProfileOut.model_validate(profile)


@router.patch("/{workspace_id}/profile", response_model=BusinessProfileOut)
def update_profile(
    payload: BusinessProfileUpdate,
    ctx: Annotated[WorkspaceContext, Depends(workspace_access(MemberRole.ADMIN))],
    db: DbSession,
) -> BusinessProfileOut:
    """Update business profile fields (admin/owner only)."""
    profile = db.scalar(
        select(BusinessProfile).where(BusinessProfile.workspace_id == ctx.workspace_id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Business profile not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)

    log_audit(
        db,
        action="profile.update",
        user_id=ctx.user_id,
        workspace_id=ctx.workspace_id,
        entity_type="business_profile",
        entity_id=profile.id,
        details={"fields": list(payload.model_dump(exclude_unset=True))},
        message="Business profile updated",
    )
    db.commit()
    db.refresh(profile)
    return BusinessProfileOut.model_validate(profile)
