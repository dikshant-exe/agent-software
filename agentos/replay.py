"""Execution replay — replay a past execution (or an entire task) to verify
determinism, debug failures, or audit behavior.

Replay creates a new execution against the same capability with the same
input, then produces a new receipt. The original execution is never modified.
"""

from __future__ import annotations

from typing import Optional

from . import db, security
from .execution import ExecutionEngine, ExecutionNotFoundError, TaskNotFoundError


class ReplayError(Exception):
    pass


class ReplayEngine:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.execution = ExecutionEngine(organization_id)

    def replay_execution(
        self,
        *,
        identity,
        execution_id: str,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        """Replay a single execution.

        Creates a new execution under a new task (or same task) using the
        original input payload and capability. Returns the new execution + receipt.
        """
        original = self.execution.get_execution(execution_id)
        if original["organization_id"] != self.organization_id:
            raise ReplayError("Execution belongs to another organization")

        # Authorization
        from .permissions import PolicyEngine, require_permission
        engine = PolicyEngine(self.organization_id)
        require_permission(engine, identity, "execute", "execution", execution_id)

        # Re-create a task mirroring the original
        task = self.execution.get_task(original["task_id"])
        new_task = self.execution.create_task(
            identity=identity,
            workspace_id=task["workspace_id"],
            capability_id=original["capability_id"],
            name=f"Replay: {task['name']}",
            input_payload=original["input_payload"],
            description=f"Replay of execution {execution_id}",
            priority=task["priority"],
            requires_approval=task["requires_approval"],
            timeout_seconds=task["timeout_seconds"],
            idempotency_key=idempotency_key,
        )

        # Execute
        new_execution = self.execution.execute_task(
            identity=identity,
            task_id=new_task["id"],
        )

        # Receipt
        receipt = self.execution.generate_receipt(new_execution["id"])

        # Audit
        self.execution._audit(  # type: ignore[attr-defined]
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="execution.replay",
            resource_type="execution",
            resource_id=new_execution["id"],
            outcome="success" if new_execution["status"] == "completed" else "failure",
            details={"original_execution_id": execution_id},
        )

        return {
            "original_execution_id": execution_id,
            "new_task_id": new_task["id"],
            "new_execution": new_execution,
            "receipt": receipt,
        }

    def replay_task(
        self,
        *,
        identity,
        task_id: str,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        """Replay the last execution of a task."""
        task = self.execution.get_task(task_id)
        if task["organization_id"] != self.organization_id:
            raise ReplayError("Task belongs to another organization")

        executions = self.execution.list_executions(task_id=task_id, limit=1)
        if not executions:
            raise ReplayError("No executions to replay for this task")

        return self.replay_execution(
            identity=identity,
            execution_id=executions[0]["id"],
            idempotency_key=idempotency_key,
        )


__all__ = ["ReplayEngine", "ReplayError"]
