"""FastAPI dependencies: authentication and workspace authorisation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import has_permission, role_at_least
from app.core.security import decode_access_token
from app.db import get_db
from app.models import MemberRole, User, Workspace, WorkspaceMember

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


@dataclass
class WorkspaceContext:
    """Resolved workspace + the current user's membership inside it."""

    workspace: Workspace
    member: WorkspaceMember
    user: User
    role: MemberRole

    @property
    def workspace_id(self) -> int:
        return self.workspace.id

    @property
    def user_id(self) -> int:
        return self.user.id


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Resolve the authenticated user from a Bearer JWT.

    Raises 401 for missing/invalid/expired tokens or deactivated accounts.
    """
    if credentials is None:
        raise _unauthorized("Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Session expired, please log in again") from None
    except jwt.PyJWTError:
        raise _unauthorized("Invalid authentication token") from None

    user_id = payload.get("sub")
    if not user_id or not str(user_id).isdigit():
        raise _unauthorized("Invalid authentication token")

    user = db.scalar(select(User).where(User.id == int(user_id)))
    if user is None or not user.is_active:
        raise _unauthorized("Account not found or deactivated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def workspace_access(required_role: MemberRole = MemberRole.VIEWER):
    """Dependency factory enforcing workspace-level authorisation.

    - 404 when the workspace does not exist *or* the user is not a member
      (existence of other workspaces is never leaked).
    - 403 when the member's role is below `required_role`.
    """

    def dependency(
        workspace_id: int,
        db: DbSession,
        user: CurrentUser,
    ) -> WorkspaceContext:
        workspace = db.get(Workspace, workspace_id)
        membership = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user.id,
            )
        )
        if workspace is None or membership is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        if not role_at_least(membership.role, required_role):
            raise HTTPException(
                status_code=403,
                detail=f"This action requires the '{required_role.value}' role or higher",
            )
        return WorkspaceContext(
            workspace=workspace, member=membership, user=user, role=membership.role
        )

    return dependency


def require_permission(capability: str):
    """Dependency factory checking a named capability from constants.PERMISSIONS."""

    def dependency(ctx: Annotated[WorkspaceContext, Depends(workspace_access())]) -> WorkspaceContext:
        if not has_permission(ctx.role, capability):
            raise HTTPException(
                status_code=403,
                detail=f"Not permitted: '{capability}' is not granted to your role",
            )
        return ctx

    return dependency
