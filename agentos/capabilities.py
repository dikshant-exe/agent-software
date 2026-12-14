"""Capability registry — discoverable, machine-readable agent capabilities.

Agents can list, search, and retrieve capabilities with full input/output
schemas, required permissions, and error definitions.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from . import db
from .auth import Identity
from .permissions import PermissionError, PolicyEngine, require_permission


class CapabilityNotFoundError(Exception):
    pass


class CapabilityRegistry:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id

    def list_capabilities(
        self,
        *,
        status: Optional[str] = None,
        slug: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM capabilities WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        if slug:
            query += " AND slug = ?"
            params.append(slug)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()

        return [self._row_to_dict(row) for row in rows]

    def get_capability(self, capability_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM capabilities WHERE id = ? AND organization_id = ?",
                (capability_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise CapabilityNotFoundError(f"Capability not found: {capability_id}")
        return self._row_to_dict(row)

    def get_capability_by_slug(self, slug: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM capabilities WHERE slug = ? AND organization_id = ?",
                (slug, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise CapabilityNotFoundError(f"Capability not found: {slug}")
        return self._row_to_dict(row)

    def create_capability(
        self,
        *,
        name: str,
        slug: str,
        description: str,
        input_schema: dict,
        output_schema: dict,
        required_permissions: list,
        execution_constraints: dict,
        version: str = "1.0.0",
        documentation_url: Optional[str] = None,
        is_mcp: bool = False,
        mcp_server_uri: Optional[str] = None,
        error_definitions: Optional[list] = None,
    ) -> dict:
        capability_id = self._generate_id()
        import json

        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO capabilities
                  (id, organization_id, name, slug, description, input_schema,
                   output_schema, required_permissions, execution_constraints,
                   version, documentation_url, is_mcp, mcp_server_uri,
                   error_definitions, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    capability_id,
                    self.organization_id,
                    name,
                    slug,
                    description,
                    json.dumps(input_schema),
                    json.dumps(output_schema),
                    json.dumps(required_permissions),
                    json.dumps(execution_constraints),
                    version,
                    documentation_url,
                    1 if is_mcp else 0,
                    mcp_server_uri,
                    json.dumps(error_definitions or []),
                    self._now(),
                    self._now(),
                ),
            )
        return self.get_capability(capability_id)

    def update_capability(self, capability_id: str, **fields: Any) -> dict:
        self.get_capability(capability_id)  # ensure exists
        allowed = {
            "name", "slug", "description", "input_schema", "output_schema",
            "required_permissions", "execution_constraints", "version",
            "status", "documentation_url", "is_mcp", "mcp_server_uri",
            "error_definitions",
        }
        updates = []
        params: list[Any] = []
        import json

        for field, value in fields.items():
            if field not in allowed:
                continue
            if field in ("input_schema", "output_schema", "required_permissions",
                         "execution_constraints", "error_definitions"):
                value = json.dumps(value)
            updates.append(f"{field} = ?")
            params.append(value)
        if not updates:
            return self.get_capability(capability_id)

        updates.append("updated_at = ?")
        params.append(self._now())
        params.append(capability_id)

        with db.transaction() as conn:
            conn.execute(
                f"UPDATE capabilities SET {', '.join(updates)} WHERE id = ?",
                params,
            )
        return self.get_capability(capability_id)

    def delete_capability(self, capability_id: str) -> None:
        self.get_capability(capability_id)
        with db.transaction() as conn:
            conn.execute(
                "DELETE FROM capabilities WHERE id = ? AND organization_id = ?",
                (capability_id, self.organization_id),
            )

    def check_permission(self, identity: Identity, capability: dict) -> None:
        """Require that the identity can execute the capability."""
        required = []
        try:
            required = json.loads(capability.get("required_permissions", "[]"))
        except Exception:
            required = []
        engine = PolicyEngine(self.organization_id)
        for perm_slug in required:
            require_permission(
                engine,
                identity,
                "execute",
                "capability",
                capability["id"],
                context={"capability_slug": capability.get("slug")},
            )

    @staticmethod
    def _row_to_dict(row) -> dict:
        import json

        return {
            "id": row["id"],
            "organization_id": row["organization_id"],
            "name": row["name"],
            "slug": row["slug"],
            "description": row["description"],
            "input_schema": json.loads(row["input_schema"] or "{}"),
            "output_schema": json.loads(row["output_schema"] or "{}"),
            "required_permissions": json.loads(row["required_permissions"] or "[]"),
            "execution_constraints": json.loads(row["execution_constraints"] or "{}"),
            "version": row["version"],
            "status": row["status"],
            "is_mcp": bool(row["is_mcp"]),
            "mcp_server_uri": row["mcp_server_uri"],
            "error_definitions": json.loads(row["error_definitions"] or "[]"),
            "documentation_url": row["documentation_url"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _generate_id() -> str:
        from .security import generate_id

        return generate_id()

    @staticmethod
    def _now() -> str:
        from .security import current_timestamp

        return current_timestamp()


__all__ = [
    "CapabilityRegistry",
    "CapabilityNotFoundError",
]
