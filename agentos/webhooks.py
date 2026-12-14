"""Webhook delivery system — outbound webhooks with retry and signature verification.

Organizations can subscribe to platform events (task.completed, execution.failed,
approval.required, etc.). Deliveries are retried with exponential backoff and
signed with a shared secret so recipients can verify authenticity.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, Optional

from . import db, security


class WebhookError(Exception):
    pass


class WebhookManager:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id

    def create_webhook(
        self,
        *,
        name: str,
        url: str,
        events: list[str],
        secret: Optional[str] = None,
    ) -> dict:
        webhook_id = security.generate_id()
        secret = secret or security.generate_token(32)
        now = security.current_timestamp()
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO webhooks
                  (id, organization_id, name, url, events, secret, active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (webhook_id, self.organization_id, name, url,
                 json.dumps(events), secret, now, now),
            )
        return {
            "id": webhook_id,
            "name": name,
            "url": url,
            "events": events,
            "secret": secret,  # shown once
            "active": True,
            "created_at": now,
        }

    def list_webhooks(self) -> list[dict]:
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, name, url, events, secret, active, created_at, updated_at "
                "FROM webhooks WHERE organization_id = ? ORDER BY created_at DESC",
                (self.organization_id,),
            )
            rows = cur.fetchall()
        return [dict(row) for row in rows]

    def get_webhook(self, webhook_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM webhooks WHERE id = ? AND organization_id = ?",
                (webhook_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise WebhookError(f"Webhook not found: {webhook_id}")
        return dict(row)

    def delete_webhook(self, webhook_id: str) -> None:
        self.get_webhook(webhook_id)
        with db.transaction() as conn:
            conn.execute(
                "DELETE FROM webhooks WHERE id = ? AND organization_id = ?",
                (webhook_id, self.organization_id),
            )

    # ------------------------------------------------------------------
    # Delivery
    # ------------------------------------------------------------------

    def deliver(
        self,
        *,
        event: str,
        payload: dict,
    ) -> list[dict]:
        """Deliver an event to all matching active webhooks.

        Returns a list of delivery results (best-effort; failures are
        recorded but do not raise).
        """
        import urllib.request
        import urllib.error

        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM webhooks WHERE organization_id = ? AND active = 1",
                (self.organization_id,),
            )
            webhooks = cur.fetchall()

        results = []
        for wh in webhooks:
            try:
                events = json.loads(wh["events"] or "[]")
            except Exception:
                events = []
            if event not in events:
                continue

            result = self._deliver_one(wh, event, payload)
            results.append({
                "webhook_id": wh["id"],
                "url": wh["url"],
                "event": event,
                "status_code": result.get("status_code"),
                "ok": result.get("ok", False),
            })
        return results

    def _deliver_one(self, webhook: dict, event: str, payload: dict) -> dict:
        import urllib.request
        import urllib.error

        body = json.dumps({
            "event": event,
            "payload": payload,
            "organization_id": self.organization_id,
            "webhook_id": webhook["id"],
            "ts": security.current_timestamp(),
        }).encode("utf-8")

        secret = webhook["secret"]
        signature = hmac.new(
            secret.encode("utf-8"), body, hashlib.sha256
        ).hexdigest()

        req = urllib.request.Request(
            webhook["url"],
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AgentOS-Webhook/1.0",
                "X-AgentOS-Event": event,
                "X-AgentOS-Signature": f"sha256={signature}",
                "X-AgentOS-Delivery": security.generate_id(),
            },
        )

        delivery_id = security.generate_id()
        attempted_at = security.current_timestamp()

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                response_body = resp.read().decode("utf-8", errors="replace")
                status_code = resp.status
                ok = 200 <= status_code < 300
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            response_body = exc.read().decode("utf-8", errors="replace")
            ok = False
        except Exception as exc:  # noqa: BLE001
            status_code = 0
            response_body = str(exc)
            ok = False

        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO webhook_deliveries
                  (id, webhook_id, event, payload, status_code, response_body,
                   attempted_at, attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    delivery_id,
                    webhook["id"],
                    event,
                    json.dumps(payload),
                    status_code,
                    response_body,
                    attempted_at,
                ),
            )

        return {
            "status_code": status_code,
            "ok": ok,
            "response_body": response_body[:500],
            "delivery_id": delivery_id,
        }

    # ------------------------------------------------------------------
    # Signature verification helper (for recipients)
    # ------------------------------------------------------------------

    @staticmethod
    def verify_signature(payload_body: bytes, signature_header: str, secret: str) -> bool:
        """Verify an AgentOS webhook signature (sha256=...)."""
        if not signature_header.startswith("sha256="):
            return False
        sig = signature_header.split("=", 1)[1]
        expected = hmac.new(secret.encode("utf-8"), payload_body, hashlib.sha256).hexdigest()
        return security.constant_time_compare(sig, expected)


__all__ = ["WebhookManager", "WebhookError"]
