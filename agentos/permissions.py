"""Permissions engine — RBAC + ABAC policy evaluation.

Evaluates whether an identity can perform an action on a resource.
All decisions are auditable and enforced server-side. Authorization fails
closed: if no matching allow policy exists, access is denied.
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
        self._permissions_by_id: dict[str, dict] = {}
        self._policies: list[dict] = []

    def _load(self) -> None:
        """Load permissions and policies fresh from the database.

        Reloads on every call so that policy changes take effect
        immediately — there is no stale cache that could authorize a
        revoked permission or deny a newly granted one.
        """
        self._permissions_by_id = {}
        self._policies = []
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM permissions WHERE organization_id = ?",
                (self.organization_id,),
            )
            for row in cur.fetchall():
                self._permissions_by_id[row["id"]] = dict(row)
            cur.execute(
                "SELECT * FROM policies WHERE organization_id = ?",
                (self.organization_id,),
            )
            self._policies = [dict(row) for row in cur.fetchall()]

    @staticmethod
    def _eval_conditions(conditions: dict, context: dict) -> bool:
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

    def _policy_matches(
        self,
        policy: dict,
        identity: Identity,
        action: str,
        resource_type: str,
        resource_id: Optional[str],
        context: dict,
    ) -> bool:
        """Return True if a single policy applies to this request."""
        perm = self._permissions_by_id.get(policy["permission_id"])
        if not perm:
            return False
        # Action must match, or be "manage" which matches any action.
        if perm["action"] not in (action, "manage"):
            return False
        # Resource type must match, or be wildcard "*".
        if perm["resource_type"] not in (resource_type, "*"):
            return False
        # ABAC conditions.
        if not self._eval_conditions(
            json.loads(policy["conditions"] or "{}"), context
        ):
            return False
        # Expiry.
        if security_expired(policy):
            return False
        # Subject must match the identity.
        subject_type = policy["subject_type"]
        subject_id = policy["subject_id"]
        if subject_type == "agent":
            if identity.actor_type != "agent":
                return False
            if identity.actor_id != subject_id:
                return False
        elif subject_type == "user":
            if identity.actor_type != "user":
                return False
            if identity.actor_id != subject_id:
                return False
        elif subject_type == "role":
            if subject_id not in identity.roles:
                return False
        else:
            # Unknown subject type — fail closed.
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
        """Return True if the identity is allowed to perform the action.

        Fails closed: returns False unless a matching allow policy exists
        and no matching deny policy overrides it.
        """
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

        # Deny-override: any matching deny policy wins immediately.
        for policy in self._policies:
            if policy["effect"] != "deny":
                continue
            if self._policy_matches(
                policy, identity, action, resource_type, resource_id, context
            ):
                return False

        # Allow: at least one matching allow policy.
        for policy in self._policies:
            if policy["effect"] != "allow":
                continue
            if self._policy_matches(
                policy, identity, action, resource_type, resource_id, context
            ):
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
