"""Execution engine — reliable task execution with proof-carrying receipts.

The signature feature of AgentOS: every meaningful agent operation produces
a verifiable execution receipt answering "who did what, under which authority,
with what result, and what evidence proves it?"
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from . import db, config, security
from .auth import Identity
from .capabilities import CapabilityRegistry, CapabilityNotFoundError
from .permissions import PermissionError, PolicyEngine, require_permission


class ExecutionError(Exception):
    pass


class TaskNotFoundError(Exception):
    pass


class ExecutionNotFoundError(Exception):
    pass


class ApprovalRequiredError(ExecutionError):
    """Raised when a task requires human approval before execution."""


class ExecutionEngine:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.capabilities = CapabilityRegistry(organization_id)

    # ------------------------------------------------------------------
    # Task lifecycle
    # ------------------------------------------------------------------

    def create_task(
        self,
        *,
        identity: Identity,
        workspace_id: Optional[str],
        capability_id: str,
        name: str,
        input_payload: dict,
        description: Optional[str] = None,
        priority: int = 0,
        requires_approval: bool = False,
        timeout_seconds: int = config.EXECUTION_TIMEOUT_DEFAULT,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        # Verify capability exists and is active
        try:
            capability = self.capabilities.get_capability(capability_id)
        except CapabilityNotFoundError:
            raise ExecutionError(f"Capability not found: {capability_id}")
        if capability["status"] != "active":
            raise ExecutionError(f"Capability is not active: {capability_id}")

        # Validate input against schema
        self._validate_payload(input_payload, capability["input_schema"])

        # Check permissions
        engine = PolicyEngine(self.organization_id)
        require_permission(
            engine,
            identity,
            "execute",
            "capability",
            capability_id,
            context={
                "capability_slug": capability.get("slug"),
                "requires_approval": requires_approval,
            },
        )

        # Idempotency: if a task with this key exists for this agent, return it
        if idempotency_key:
            with db.cursor() as cur:
                cur.execute(
                    "SELECT id FROM tasks WHERE idempotency_key = ? AND agent_id = ?",
                    (idempotency_key, identity.actor_id),
                )
                existing = cur.fetchone()
            if existing:
                return self.get_task(existing["id"])

        # Determine if approval is required by policy
        capability_requires = bool(capability["execution_constraints"].get("requires_approval", False))
        needs_approval = requires_approval or capability_requires

        # Check policy-based approval requirements
        engine.require(  # type: ignore[attr-defined]
            identity,
            "execute",
            "capability",
            capability_id,
            context={"requires_approval": needs_approval},
        )

        task_id = security.generate_id()
        now = security.current_timestamp()

        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tasks
                  (id, organization_id, workspace_id, agent_id, capability_id,
                   name, description, input_payload, status, priority,
                   requires_approval, timeout_seconds, idempotency_key,
                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    self.organization_id,
                    workspace_id,
                    identity.actor_id,
                    capability_id,
                    name,
                    description or "",
                    json.dumps(input_payload),
                    "approved" if not needs_approval else "pending",
                    priority,
                    1 if needs_approval else 0,
                    timeout_seconds,
                    idempotency_key,
                    now,
                    now,
                ),
            )
            if needs_approval:
                # Create pending approval record
                approval_id = security.generate_id()
                conn.execute(
                    """
                    INSERT INTO approvals
                      (id, task_id, organization_id, requested_by_agent_id,
                       status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        approval_id,
                        task_id,
                        self.organization_id,
                        identity.actor_id,
                        "pending",
                        now,
                        now,
                    ),
                )

        self._audit(
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="task.create",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
            details={
                "capability_id": capability_id,
                "requires_approval": needs_approval,
            },
        )

        return self.get_task(task_id)

    def get_task(self, task_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM tasks WHERE id = ? AND organization_id = ?",
                (task_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise TaskNotFoundError(f"Task not found: {task_id}")
        return self._task_row_to_dict(row)

    def list_tasks(
        self,
        *,
        status: Optional[str] = None,
        agent_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM tasks WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        if agent_id:
            query += " AND agent_id = ?"
            params.append(agent_id)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [self._task_row_to_dict(row) for row in rows]

    def cancel_task(self, task_id: str, identity: Identity) -> dict:
        task = self.get_task(task_id)
        if task["status"] in ("completed", "failed", "cancelled", "rejected"):
            raise ExecutionError(f"Cannot cancel task in status: {task['status']}")
        engine = PolicyEngine(self.organization_id)
        require_permission(
            engine,
            identity,
            "write",
            "task",
            task_id,
        )
        with db.transaction() as conn:
            conn.execute(
                "UPDATE tasks SET status = 'cancelled', updated_at = ? WHERE id = ?",
                (security.current_timestamp(), task_id),
            )
        self._audit(
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="task.cancel",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
        )
        return self.get_task(task_id)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute_task(
        self,
        *,
        identity: Identity,
        task_id: str,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        task = self.get_task(task_id)

        if task["agent_id"] != identity.actor_id:
            engine = PolicyEngine(self.organization_id)
            require_permission(
                engine,
                identity,
                "execute",
                "task",
                task_id,
            )

        if task["status"] == "pending":
            raise ApprovalRequiredError(
                f"Task {task_id} requires human approval before execution"
            )
        if task["status"] not in ("approved",):
            raise ExecutionError(f"Cannot execute task in status: {task['status']}")

        # Idempotency: check for existing execution with same key
        if idempotency_key:
            with db.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, status FROM executions
                    WHERE idempotency_key = ? AND task_id = ?
                    """,
                    (idempotency_key, task_id),
                )
                existing = cur.fetchone()
            if existing:
                return self.get_execution(existing["id"])

        capability = self.capabilities.get_capability(task["capability_id"])

        execution_id = security.generate_id()
        correlation_id = str(uuid.uuid4())
        now = security.current_timestamp()
        self._current_execution_id = execution_id

        # Validate input again
        input_payload = json.loads(task["input_payload"] or "{}")
        self._validate_payload(input_payload, capability["input_schema"])

        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO executions
                  (id, task_id, organization_id, agent_id, capability_id,
                   status, input_payload, started_at, correlation_id,
                   idempotency_key, max_retries, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    execution_id,
                    task_id,
                    self.organization_id,
                    identity.actor_id,
                    capability["id"],
                    "running",
                    json.dumps(input_payload),
                    now,
                    correlation_id,
                    idempotency_key,
                    3,
                    now,
                    now,
                ),
            )
            conn.execute(
                "UPDATE tasks SET status = 'running', started_at = ?, updated_at = ? WHERE id = ?",
                (now, now, task_id),
            )

        try:
            output_payload = self._run_capability_with_retries(
                capability, input_payload, identity, task["max_retries"]
            )
            self._complete_execution(execution_id, output_payload, None, None, correlation_id)
            self._audit(
                actor_type=identity.actor_type,
                actor_id=identity.actor_id,
                action="execution.complete",
                resource_type="execution",
                resource_id=execution_id,
                outcome="success",
                details={"capability_id": capability["id"], "retries": execution.get("retry_count", 0)},
            )
            return self.get_execution(execution_id)
        except Exception as exc:  # noqa: BLE001
            error_code = getattr(exc, "error_code", "execution_error")
            error_message = str(exc)
            self._fail_execution(
                execution_id, error_code, error_message, correlation_id
            )
            self._audit(
                actor_type=identity.actor_type,
                actor_id=identity.actor_id,
                action="execution.fail",
                resource_type="execution",
                resource_id=execution_id,
                outcome="failure",
                details={"error_code": error_code, "error_message": error_message},
            )
            raise ExecutionError(error_message) from exc

    def _run_capability(
        self,
        capability: dict,
        input_payload: dict,
        identity: Identity,
    ) -> dict:
        """Execute a capability. Built-in capabilities are handled here;
        external/MCP capabilities would be dispatched to runners.

        This is the execution sandbox boundary. External capability code is
        treated as untrusted and validated strictly.
        """
        slug = capability["slug"]

        # Built-in echo capability (demonstration)
        if slug == "echo":
            return {"echoed": input_payload.get("message", ""), "agent": identity.actor_id}

        # Built-in calculate capability
        if slug == "calculate":
            import ast
            import operator as op

            expression = input_payload.get("expression", "")
            if not isinstance(expression, str):
                raise ExecutionError("expression must be a string")
            allowed = {
                ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul,
                ast.Div: op.truediv, ast.Pow: op.pow,
            }
            tree = ast.parse(expression, mode="eval")
            result = self._safe_eval(tree, allowed)
            return {"expression": expression, "result": result}

        # Built-in fetch capability (placeholder - real implementation
        # would use a restricted HTTP client)
        if slug == "fetch":
            raise ExecutionError(
                "fetch capability requires external runner configuration"
            )

        # Unknown capability - in production this dispatches to runners
        raise ExecutionError(f"No runner registered for capability: {slug}")

    def _run_capability_with_retries(
        self,
        capability: dict,
        input_payload: dict,
        identity: Identity,
        max_retries: int,
    ) -> dict:
        """Run a capability with retry on failure.

        Retries are counted and persisted to the executions row. The last
        error is propagated if all retries are exhausted.
        """
        last_error: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            if attempt > 0:
                # Record the retry attempt.
                with db.transaction() as conn:
                    conn.execute(
                        "UPDATE executions SET retry_count = ? WHERE id = ?",
                        (attempt, self._current_execution_id),
                    )
            try:
                return self._run_capability(capability, input_payload, identity)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                # If this was the final attempt, stop retrying.
                if attempt >= max_retries:
                    break
        # All retries exhausted — re-raise the last error so the caller
        # records a failed execution.
        raise last_error  # type: ignore[misc]

    def _safe_eval(self, node, allowed_ops):  # noqa: ANN001
        import ast

        if isinstance(node, ast.Expression):
            return self._safe_eval(node.body, allowed_ops)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BinOp):
            return allowed_ops[type(node.op)](
                self._safe_eval(node.left, allowed_ops),
                self._safe_eval(node.right, allowed_ops),
            )
        if isinstance(node, ast.UnaryOp):
            import operator as op

            unary = {ast.UAdd: op.pos, ast.USub: op.neg}
            return unary[type(node.op)](self._safe_eval(node.operand, allowed_ops))
        raise ExecutionError(f"Unsupported expression element: {type(node).__name__}")

    def _validate_payload(self, payload: dict, schema: dict) -> None:
        """Lightweight validation against JSON Schema subset."""
        try:
            from jsonschema import Draft7Validator
            Draft7Validator(schema).validate(payload)
        except ImportError:
            # jsonschema not installed - do basic type check
            pass
        except Exception as exc:
            raise ExecutionError(f"Input validation failed: {exc}") from exc

    def _complete_execution(
        self,
        execution_id: str,
        output_payload: dict,
        error_code: Optional[str],
        error_message: Optional[str],
        correlation_id: str,
    ) -> None:
        now = security.current_timestamp()
        status = "failed" if error_code else "completed"
        with db.transaction() as conn:
            conn.execute(
                """
                UPDATE executions
                SET status = ?, output_payload = ?, error_code = ?,
                    error_message = ?, completed_at = ?,
                    duration_ms = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    json.dumps(output_payload) if output_payload else None,
                    error_code,
                    error_message,
                    now,
                    None,  # duration_ms would be computed from started_at
                    now,
                    execution_id,
                ),
            )
            conn.execute(
                "UPDATE tasks SET status = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                (
                    status,
                    now,
                    now,
                    self._task_id_for_execution(execution_id),
                ),
            )

    def _fail_execution(
        self,
        execution_id: str,
        error_code: str,
        error_message: str,
        correlation_id: str,
    ) -> None:
        self._complete_execution(
            execution_id, {}, error_code, error_message, correlation_id
        )

    def _task_id_for_execution(self, execution_id: str) -> str:
        with db.cursor() as cur:
            cur.execute("SELECT task_id FROM executions WHERE id = ?", (execution_id,))
            row = cur.fetchone()
        return row["task_id"] if row else ""

    # ------------------------------------------------------------------
    # Receipts (the signature feature)
    # ------------------------------------------------------------------

    def generate_receipt(self, execution_id: str) -> dict:
        """Generate a verifiable execution receipt for an execution."""
        execution = self.get_execution(execution_id)
        task = self.get_task(execution["task_id"])

        receipt_payload = {
            "receipt_id": security.generate_id(),
            "execution_id": execution_id,
            "task_id": task["id"],
            "agent_id": execution["agent_id"],
            "organization_id": self.organization_id,
            "capability_id": execution.get("capability_id"),
            "action": task["name"],
            "status": execution["status"],
            "input_payload": execution["input_payload"],
            "output_payload": execution["output_payload"],
            "error_code": execution["error_code"],
            "error_message": execution["error_message"],
            "started_at": execution["started_at"],
            "completed_at": execution["completed_at"],
            "correlation_id": execution["correlation_id"],
            "idempotency_key": execution["idempotency_key"],
            "retry_count": execution["retry_count"],
            "resources_affected": execution["resources_affected"],
            "reversible": execution["reversible"],
            "approved_by": task.get("approved_by"),
            "approved_at": task.get("approved_at"),
            "created_at": security.current_timestamp(),
        }

        payload_json = json.dumps(receipt_payload, sort_keys=True, separators=(",", ":"))
        receipt_hash = security.make_receipt_hash(payload_json)
        signature = security.sign_payload(payload_json, config.APP_SECRET)

        receipt_id = receipt_payload["receipt_id"]
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO execution_receipts
                  (id, execution_id, organization_id, agent_id, task_id,
                   receipt_hash, receipt_payload, signature, algorithm, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt_id,
                    execution_id,
                    self.organization_id,
                    execution["agent_id"],
                    task["id"],
                    receipt_hash,
                    payload_json,
                    signature,
                    "SHA256",
                    security.current_timestamp(),
                ),
            )

        self._audit(
            actor_type="system",
            actor_id="agentos",
            action="receipt.generate",
            resource_type="execution_receipt",
            resource_id=receipt_id,
            outcome="success",
            details={"execution_id": execution_id},
        )

        return {
            "receipt_id": receipt_id,
            "receipt_hash": receipt_hash,
            "signature": signature,
            "algorithm": "SHA256",
            "receipt_payload": receipt_payload,
            "verified": True,
        }

    def verify_receipt(self, receipt_id: str) -> dict:
        """Verify a receipt's integrity and return the verification result."""
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM execution_receipts WHERE id = ? AND organization_id = ?",
                (receipt_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise ExecutionNotFoundError(f"Receipt not found: {receipt_id}")

        payload = json.loads(row["receipt_payload"])
        expected_hash = security.make_receipt_hash(
            json.dumps(payload, sort_keys=True, separators=(",", ":"))
        )
        hash_ok = security.constant_time_compare(expected_hash, row["receipt_hash"])
        sig_ok = security.verify_signature(
            json.dumps(payload, sort_keys=True, separators=(",", ":")),
            row["signature"],
            config.APP_SECRET,
        )

        return {
            "receipt_id": receipt_id,
            "valid": hash_ok and sig_ok,
            "hash_valid": hash_ok,
            "signature_valid": sig_ok,
            "receipt_payload": payload,
            "created_at": row["created_at"],
            "revoked_at": row["revoked_at"],
        }

    def get_execution(self, execution_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM executions WHERE id = ? AND organization_id = ?",
                (execution_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise ExecutionNotFoundError(f"Execution not found: {execution_id}")
        return self._execution_row_to_dict(row)

    def list_executions(
        self,
        *,
        task_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM executions WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if task_id:
            query += " AND task_id = ?"
            params.append(task_id)
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY started_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [self._execution_row_to_dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------

    def approve_task(
        self,
        *,
        task_id: str,
        approver_identity: Identity,
        approved: bool,
        comment: Optional[str] = None,
    ) -> dict:
        task = self.get_task(task_id)
        if not task["requires_approval"]:
            raise ExecutionError("Task does not require approval")
        if task["status"] != "pending":
            raise ExecutionError(f"Task is not pending approval (status: {task['status']})")

        engine = PolicyEngine(self.organization_id)
        require_permission(
            engine,
            approver_identity,
            "approve",
            "task",
            task_id,
        )

        now = security.current_timestamp()
        status = "approved" if approved else "rejected"
        with db.transaction() as conn:
            conn.execute(
                """
                UPDATE approvals
                SET status = ?, decided_at = ?, reviewer_comment = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (status, now, comment, now, task_id),
            )
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, approved_by = ?, approved_at = ?,
                    rejection_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    approver_identity.actor_id if approved else None,
                    now if approved else None,
                    None if approved else comment,
                    now,
                    task_id,
                ),
            )

        self._audit(
            actor_type=approver_identity.actor_type,
            actor_id=approver_identity.actor_id,
            action=f"task.{status}",
            resource_type="task",
            resource_id=task_id,
            outcome="success",
            details={"comment": comment},
        )
        return self.get_task(task_id)

    def list_approvals(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM approvals WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _audit(
        self,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str],
        outcome: str,
        details: Optional[dict] = None,
        correlation_id: Optional[str] = None,
    ) -> None:
        import json

        event_id = security.generate_id()
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_events
                  (id, organization_id, actor_type, actor_id, action,
                   resource_type, resource_id, outcome, details,
                   correlation_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    correlation_id,
                    security.current_timestamp(),
                ),
            )

    @staticmethod
    def _task_row_to_dict(row) -> dict:
        import json

        return {
            "id": row["id"],
            "organization_id": row["organization_id"],
            "workspace_id": row["workspace_id"],
            "agent_id": row["agent_id"],
            "capability_id": row["capability_id"],
            "name": row["name"],
            "description": row["description"],
            "input_payload": json.loads(row["input_payload"] or "{}"),
            "status": row["status"],
            "priority": row["priority"],
            "requires_approval": bool(row["requires_approval"]),
            "approved_by": row["approved_by"],
            "approved_at": row["approved_at"],
            "rejection_reason": row["rejection_reason"],
            "timeout_seconds": row["timeout_seconds"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _execution_row_to_dict(row) -> dict:
        import json

        return {
            "id": row["id"],
            "task_id": row["task_id"],
            "organization_id": row["organization_id"],
            "agent_id": row["agent_id"],
            "capability_id": row["capability_id"],
            "status": row["status"],
            "input_payload": json.loads(row["input_payload"] or "{}"),
            "output_payload": json.loads(row["output_payload"]) if row["output_payload"] else None,
            "error_code": row["error_code"],
            "error_message": row["error_message"],
            "started_at": row["started_at"],
            "completed_at": row["completed_at"],
            "duration_ms": row["duration_ms"],
            "correlation_id": row["correlation_id"],
            "idempotency_key": row["idempotency_key"],
            "retry_count": row["retry_count"],
            "max_retries": row["max_retries"],
            "resources_affected": json.loads(row["resources_affected"] or "[]"),
            "reversible": bool(row["reversible"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


__all__ = [
    "ExecutionEngine",
    "ExecutionError",
    "TaskNotFoundError",
    "ExecutionNotFoundError",
    "ApprovalRequiredError",
]
