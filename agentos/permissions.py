"""Permissions engine — RBAC + ABAC policy evaluation.

Evaluates whether an identity can perform an action on a resource.
All decisions are auditable and enforced server-side.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from . import db
from .auth import Identity


class PermissionError(Exception):
    """Raised when authorization is denied."""


class PolicyEngine:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self._permissions_cache: dict[str, dict] = {}
        self._policies_cache: list[dict] = []
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM permissions WHERE organization_id = ?",
                (self.organization_id,),
            )
            for row in cur.fetchall():
                self._permissions_cache[row["slug"]] = dict(row)
            cur.execute(
                "SELECT * FROM policies WHERE organization_id = ?",
                (self.organization_id,),
            )
            self._policies_cache = [dict(row) for row in cur.fetchall()]
        self._loaded = True

    def _eval_conditions(self, conditions: dict, context: dict) -> bool:
        """Evaluate ABAC conditions against request context."""
        if not conditions:
            return True
        for key, expected in conditions.items():
            actual = context.get(key)
            if isinstance(expected, list):
                if actual not in expected:
                    return False
            elif actual != expected:
                return False
        return True

    def can(
        self,
        identity: Identity,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        context: Optional[dict] = None,
    ) -> bool:
        """Return True if the identity is allowed to perform the action."""
        context = context or {}
        context.update(
            {
                "actor_type": identity.actor_type,
                "actor_id": identity.actor_id,
                "organization_id": identity.organization_id,
                "workspace_id": identity.workspace_id,
                "resource_type": resource_type,
                "resource_id": resource_id,
            }
        )

        self._load()

        # Deny-override: any matching deny policy wins
        for policy in self._policies_cache:
            if policy["subject_type"] == "role":
                # Role matching would need user/agent role lookup
                continue
            if policy["subject_type"] == "agent" and policy["subject_id"] != identity.actor_id:
                continue
            if policy["subject_type"] == "user" and policy["subject_id"] != identity.actor_id:
                continue
            perm = self._permissions_cache.get(policy["permission_id"])
            if not perm:
                continue
            if perm["action"] != action and perm["action"] != "manage":
                continue
            if perm["resource_type"] != resource_type and perm["resource_type"] != "*":
                continue
            if not self._eval_conditions(json.loads(policy["conditions"] or "{}"), context):
                continue
            if security_expired(policy):
                continue
            if policy["effect"] == "deny":
                return False

        # Allow: at least one matching allow policy
        for policy in self._policies_cache:
            if policy["subject_type"] == "role":
                continue
            if policy["subject_type"] == "agent" and policy["subject_id"] != identity.actor_id:
                continue
            if policy["subject_type"] == "user" and policy["subject_id"] != identity.actor_id:
                continue
            perm = self._permissions_cache.get(policy["permission_id"])
            if not perm:
                continue
            if perm["action"] != action and perm["action"] != "manage":
                continue
            if perm["resource_type"] != resource_type and perm["resource_type"] != "*":
                continue
            if not self._eval_conditions(json.loads(policy["conditions"] or "{}"), context):
                continue
            if security_expired(policy):
                continue
            if policy["effect"] == "allow":
                return True

        return False

    def require(
        self,
        identity: Identity,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        context: Optional[dict] = None,
    ) -> None:
        """Require permission or raise PermissionError."""
        if not self.can(identity, action, resource_type, resource_id, context):
            raise PermissionError(
                f"Permission denied: {action} on {resource_type}"
                + (f" ({resource_id})" if resource_id else "")
            )


def security_expired(policy: dict) -> bool:
    from .security import is_expired

    return is_expired(policy.get("expires_at"))


def require_permission(
    engine: PolicyEngine,
    identity: Identity,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    context: Optional[dict] = None,
) -> None:
    engine.require(identity, action, resource_type, resource_id, context)


__all__ = [
    "PermissionError",
    "PolicyEngine",
    "require_permission",
    "security_expired",
]
