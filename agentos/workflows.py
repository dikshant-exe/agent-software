"""Workflow orchestration — multi-step agent workflows with state management.

Workflows chain tasks with dependencies, conditional execution, and
failure isolation. No distributed transaction guarantees are claimed.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from . import db, security
from .auth import Identity
from .execution import ExecutionEngine, ApprovalRequiredError
from .permissions import PermissionError, PolicyEngine, require_permission


class WorkflowError(Exception):
    pass


class WorkflowNotFoundError(Exception):
    pass


class WorkflowEngine:
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.execution = ExecutionEngine(organization_id)

    def create_workflow(
        self,
        *,
        identity: Identity,
        workspace_id: Optional[str],
        name: str,
        definition: dict,
        description: Optional[str] = None,
    ) -> dict:
        """Create a workflow from a definition.

        Definition format:
        {
          "steps": [
            {
              "id": "step-1",
              "capability_id": "...",
              "name": "Fetch data",
              "input_payload": {...},
              "depends_on": [],
              "condition": "...",  # optional expression
              "requires_approval": false,
              "timeout_seconds": 300
            }
          ]
        }
        """
        engine = PolicyEngine(self.organization_id)
        require_permission(engine, identity, "write", "workflow")

        # Validate definition structure
        steps = definition.get("steps", [])
        if not isinstance(steps, list) or not steps:
            raise WorkflowError("Workflow must have at least one step")
        step_ids = {s.get("id") for s in steps}
        if len(step_ids) != len(steps):
            raise WorkflowError("Duplicate step IDs")

        for step in steps:
            deps = step.get("depends_on", [])
            for dep in deps:
                if dep not in step_ids:
                    raise WorkflowError(f"Step {step['id']} depends on unknown step {dep}")

        workflow_id = security.generate_id()
        now = security.current_timestamp()

        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO workflows
                  (id, organization_id, workspace_id, name, description,
                   definition, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?)
                """,
                (
                    workflow_id,
                    self.organization_id,
                    workspace_id,
                    name,
                    description or "",
                    json.dumps(definition),
                    now,
                    now,
                ),
            )

        self._audit(
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="workflow.create",
            resource_type="workflow",
            resource_id=workflow_id,
            outcome="success",
        )
        return self.get_workflow(workflow_id)

    def get_workflow(self, workflow_id: str) -> dict:
        with db.cursor() as cur:
            cur.execute(
                "SELECT * FROM workflows WHERE id = ? AND organization_id = ?",
                (workflow_id, self.organization_id),
            )
            row = cur.fetchone()
        if not row:
            raise WorkflowNotFoundError(f"Workflow not found: {workflow_id}")
        return self._workflow_row_to_dict(row)

    def list_workflows(
        self, *, status: Optional[str] = None, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        query = "SELECT * FROM workflows WHERE organization_id = ?"
        params: list[Any] = [self.organization_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [self._workflow_row_to_dict(row) for row in rows]

    def activate_workflow(self, workflow_id: str, identity: Identity) -> dict:
        engine = PolicyEngine(self.organization_id)
        require_permission(engine, identity, "write", "workflow", workflow_id)
        workflow = self.get_workflow(workflow_id)
        if workflow["status"] not in ("draft", "revised"):
            raise WorkflowError(f"Cannot activate workflow in status: {workflow['status']}")
        now = security.current_timestamp()
        with db.transaction() as conn:
            conn.execute(
                "UPDATE workflows SET status = 'active', updated_at = ? WHERE id = ?",
                (now, workflow_id),
            )
        self._audit(
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="workflow.activate",
            resource_type="workflow",
            resource_id=workflow_id,
            outcome="success",
        )
        return self.get_workflow(workflow_id)

    def execute_workflow(
        self,
        *,
        identity: Identity,
        workflow_id: str,
        input_payload: dict,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        """Execute a workflow: create tasks for each step and run them."""
        workflow = self.get_workflow(workflow_id)
        if workflow["status"] != "active":
            raise WorkflowError(f"Workflow is not active (status: {workflow['status']})")

        engine = PolicyEngine(self.organization_id)
        require_permission(engine, identity, "execute", "workflow", workflow_id)

        definition = json.loads(workflow["definition"] or "{}")
        steps = definition.get("steps", [])

        # Topological order (simple)
        ordered = self._topological_sort(steps)

        results: list[dict] = []
        step_outputs: dict[str, dict] = {}

        for step in ordered:
            # Check condition if present
            condition = step.get("condition")
            if condition and not self._eval_condition(condition, step_outputs, input_payload):
                results.append({
                    "step_id": step["id"],
                    "skipped": True,
                    "reason": "condition not met",
                })
                continue

            # Build input payload for this step (merge step input + prior outputs)
            step_input = dict(step.get("input_payload", {}))
            step_input.update(step_outputs)

            # Create task for this step
            try:
                task = self.execution.create_task(
                    identity=identity,
                    workspace_id=workflow["workspace_id"],
                    capability_id=step["capability_id"],
                    name=step.get("name", step["id"]),
                    input_payload=step_input,
                    description=f"Workflow step: {step['id']}",
                    requires_approval=step.get("requires_approval", False),
                    timeout_seconds=step.get("timeout_seconds", 300),
                    idempotency_key=f"{idempotency_key or security.generate_id()}:{step['id']}" if idempotency_key else None,
                )
            except ApprovalRequiredError as exc:
                results.append({
                    "step_id": step["id"],
                    "skipped": True,
                    "reason": "approval required",
                    "error": str(exc),
                })
                continue

            # Execute task
            try:
                execution = self.execution.execute_task(
                    identity=identity,
                    task_id=task["id"],
                )
                results.append({
                    "step_id": step["id"],
                    "task_id": task["id"],
                    "execution_id": execution["id"],
                    "status": execution["status"],
                    "output": execution["output_payload"],
                })
                step_outputs[step["id"]] = execution["output_payload"] or {}
            except Exception as exc:  # noqa: BLE001
                results.append({
                    "step_id": step["id"],
                    "task_id": task["id"],
                    "status": "failed",
                    "error": str(exc),
                })
                # Failure isolation: continue or stop? We continue to isolate.
                # In production this would be configurable.

        return {
            "workflow_id": workflow_id,
            "status": "completed",
            "results": results,
        }

    def cancel_workflow_execution(self, workflow_id: str, identity: Identity) -> dict:
        engine = PolicyEngine(self.organization_id)
        require_permission(engine, identity, "write", "workflow", workflow_id)
        self.get_workflow(workflow_id)  # ensure exists
        # Mark workflow runs as cancelled - in production we'd track run instances
        self._audit(
            actor_type=identity.actor_type,
            actor_id=identity.actor_id,
            action="workflow.cancel",
            resource_type="workflow",
            resource_id=workflow_id,
            outcome="success",
        )
        return {"workflow_id": workflow_id, "status": "cancelled"}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _topological_sort(steps: list[dict]) -> list[dict]:
        by_id = {s["id"]: s for s in steps}
        visited: set[str] = set()
        temp: set[str] = set()
        order: list[dict] = []

        def visit(sid: str) -> None:
            if sid in visited:
                return
            if sid in temp:
                raise WorkflowError("Circular dependency detected")
            temp.add(sid)
            for dep in by_id[sid].get("depends_on", []):
                visit(dep)
            temp.discard(sid)
            visited.add(sid)
            order.append(by_id[sid])

        for sid in by_id:
            visit(sid)
        return order

    @staticmethod
    def _eval_condition(condition: str, step_outputs: dict, input_payload: dict) -> bool:
        """Simple condition evaluator: 'steps.step-id.output.key == value'."""
        try:
            return eval(condition, {"__builtins__": {}}, {"steps": step_outputs, "input": input_payload})  # noqa: S307
        except Exception:
            return False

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
    ) -> None:
        import json

        event_id = security.generate_id()
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_events
                  (id, organization_id, actor_type, actor_id, action,
                   resource_type, resource_id, outcome, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    security.current_timestamp(),
                ),
            )

    @staticmethod
    def _workflow_row_to_dict(row) -> dict:
        import json

        return {
            "id": row["id"],
            "organization_id": row["organization_id"],
            "workspace_id": row["workspace_id"],
            "name": row["name"],
            "description": row["description"],
            "definition": json.loads(row["definition"] or "{}"),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


__all__ = [
    "WorkflowEngine",
    "WorkflowError",
    "WorkflowNotFoundError",
]
