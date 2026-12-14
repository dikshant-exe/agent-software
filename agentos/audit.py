"""Audit explorer — immutable append-only audit log with exportable evidence.

Audit records are protected against unauthorized modification. All security
and permission decisions are recorded here.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from . import db, security


class AuditExplorer:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id

    def list_events(
        self,
        *,
        actor_type: Optional[str] = None,
        actor_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        outcome: Optional[str] = None,
        correlation_id: Optional[str] = None,
        start_at: Optional[str] = None,
        end_at: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM audit_events WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if actor_type:
            query += " AND actor_type = ?"
            params.append(actor_type)
        if actor_id:
            query += " AND actor_id = ?"
            params.append(actor_id)
        if action:
            query += " AND action = ?"
            params.append(action)
        if resource_type:
            query += " AND resource_type = ?"
            params.append(resource_type)
        if resource_id:
            query += " AND resource_id = ?"
            params.append(resource_id)
        if outcome:
            query += " AND outcome = ?"
            params.append(outcome)
        if correlation_id:
            query += " AND correlation_id = ?"
            params.append(correlation_id)
        if start_at:
            query += " AND created_at >= ?"
            params.append(start_at)
        if end_at:
            query += " AND created_at <= ?"
            params.append(end_at)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_event(self, event_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM audit_events WHERE id = ? AND organization_id = ?",
                (event_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise KeyError(f"Audit event not found: {event_id}")
        return self._row_to_dict(row)

    def export_events(
        self,
        *,
        start_at: Optional[str] = None,
        end_at: Optional[str] = None,
    ) -> str:
        """Export audit events as JSON lines (one event per line)."""
        events = self.list_events(
            start_at=start_at, end_at=end_at, limit=100000, offset=0
        )
        lines = [json.dumps(event, sort_keys=True) for event in events]
        return "\n".join(lines)

    def record(
        self,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str],
        outcome: str,
        details: Optional[dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> str:
        """Append an audit event. Returns the event ID."""
        import json

        event_id = security.generate_id()
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_events
                  (id, organization_id, actor_type, actor_id, action,
                   resource_type, resource_id, outcome, details,
                   ip_address, user_agent, correlation_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    self.organization_id,
                    actor_type,
                    actor_id,
                    action,
                    resource_type,
                    resource_id,
                    outcome,
                    json.dumps(details or {}),
                    ip_address,
                    user_agent,
                    correlation_id,
                    security.current_timestamp(),
                ),
            )
        return event_id

    @staticmethod
    def _row_to_dict(row) -> dict:
        import json

        return {
            "id": row["id"],
            "organization_id": row["organization_id"],
            "actor_type": row["actor_type"],
            "actor_id": row["actor_id"],
            "action": row["action"],
            "resource_type": row["resource_type"],
            "resource_id": row["resource_id"],
            "outcome": row["outcome"],
            "details": json.loads(row["details"] or "{}"),
            "ip_address": row["ip_address"],
            "user_agent": row["user_agent"],
            "correlation_id": row["correlation_id"],
            "created_at": row["created_at"],
        }


__all__ = ["AuditExplorer"]
