"""Shared constants: event vocabulary and role-based permissions."""

from __future__ import annotations

from app.models.enums import MemberRole

# Supported event types for the internal event ingestion system.
KNOWN_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "page_view",
        "signup",
        "login",
        "product_view",
        "view_item",
        "add_to_cart",
        "begin_checkout",
        "checkout",
        "purchase",
        "feature_used",
        "subscription_started",
        "subscription_cancelled",
    }
)

# Role hierarchy: higher number = more authority.
ROLE_ORDER: dict[MemberRole, int] = {
    MemberRole.VIEWER: 0,
    MemberRole.ANALYST: 1,
    MemberRole.ADMIN: 2,
    MemberRole.OWNER: 3,
}

# Capability -> minimum role required.
PERMISSIONS: dict[str, MemberRole] = {
    "workspace:read": MemberRole.VIEWER,
    "workspace:write": MemberRole.ADMIN,
    "workspace:delete": MemberRole.OWNER,
    "members:read": MemberRole.VIEWER,
    "members:manage": MemberRole.ADMIN,
    "data:read": MemberRole.VIEWER,
    "data:write": MemberRole.ANALYST,
    "analytics:read": MemberRole.VIEWER,
    "analytics:run": MemberRole.ANALYST,
    "models:train": MemberRole.ADMIN,
    "recommendations:decide": MemberRole.ADMIN,
}


def role_at_least(role: MemberRole, required: MemberRole) -> bool:
    """True when `role` satisfies or exceeds the `required` role."""
    return ROLE_ORDER[role] >= ROLE_ORDER[required]


def has_permission(role: MemberRole, capability: str) -> bool:
    """True when `role` grants `capability` (raises KeyError on typo)."""
    return role_at_least(role, PERMISSIONS[capability])
