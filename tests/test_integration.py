"""Integration tests for the full AgentOS flow — execution, receipts, approvals,
tenant isolation, and permission enforcement.

Exercises the real execution engine, capability registry, policy engine, and
receipt generation against an in-memory SQLite database.
"""

import hashlib
import hmac
import json
import sqlite3

from agentos import db, security
from agentos.capabilities import CapabilityNotFoundError
from agentos.execution import (
    ApprovalRequiredError, ExecutionError, ExecutionNotFoundError, TaskNotFoundError,
)
from agentos.permissions import PermissionError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def grant_execute(org_id, agent_id, capability_id):
    """Grant an agent permission to execute a capability (for test setup)."""
    perm_id = security.generate_id()
    policy_id = security.generate_id()
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO permissions (id, organization_id, name, slug, resource_type, action, conditions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (perm_id, org_id, "Execute echo", "execute-echo", "capability", "execute", "{}", now),
        )
        conn.execute(
            "INSERT INTO policies (id, organization_id, name, subject_type, subject_id, permission_id, effect, conditions, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'allow', '{}', ?, ?)",
            (policy_id, org_id, "Agent can execute echo", "agent", agent_id, perm_id, now, now),
        )


# ---------------------------------------------------------------------------
# Capability CRUD
# ---------------------------------------------------------------------------

def test_create_and_get_capability(exec_engine, org_id, identity_agent):
    cap = exec_engine.capabilities.create_capability(
        name="Calculate",
        slug="calculate",
        description="Safe arithmetic",
        input_schema={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
        output_schema={"type": "object", "properties": {"result": {}}, "required": ["result"]},
        required_permissions=[],
        execution_constraints={},
    )
    assert cap["name"] == "Calculate"
    assert cap["slug"] == "calculate"
    assert cap["status"] == "active"

    fetched = exec_engine.capabilities.get_capability(cap["id"])
    assert fetched["id"] == cap["id"]

    by_slug = exec_engine.capabilities.get_capability_by_slug("calculate")
    assert by_slug["id"] == cap["id"]

    listed = exec_engine.capabilities.list_capabilities()
    assert len(listed) >= 1


def test_capability_not_found(exec_engine):
    try:
        exec_engine.capabilities.get_capability("does-not-exist")
        assert False, "Should have raised"
    except CapabilityNotFoundError:
        pass


# ---------------------------------------------------------------------------
# Task create + execute + receipt (the core flow)
# ---------------------------------------------------------------------------

def test_create_and_execute_task(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Echo test",
        input_payload={"message": "hello"},
    )
    assert task["status"] == "approved"  # no approval required
    assert task["agent_id"] == identity_agent.actor_id

    execution = exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
    assert execution["status"] == "completed"
    assert execution["output_payload"]["echoed"] == "hello"

    # Receipt
    receipt = exec_engine.generate_receipt(execution["id"])
    assert receipt["receipt_payload"]["agent_id"] == identity_agent.actor_id
    assert receipt["receipt_payload"]["status"] == "completed"
    assert receipt["verified"] is True

    # Verify receipt integrity
    verified = exec_engine.verify_receipt(receipt["receipt_id"])
    assert verified["valid"] is True
    assert verified["hash_valid"] is True
    assert verified["signature_valid"] is True


def test_task_requires_approval(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Needs approval",
        input_payload={"message": "hi"},
        requires_approval=True,
    )
    assert task["status"] == "pending"

    try:
        exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
        assert False, "Should have raised ApprovalRequiredError"
    except ApprovalRequiredError:
        pass


def test_approve_then_execute(exec_engine, org_id, identity_agent, agent_id, identity_user, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Needs human approval",
        input_payload={"message": "hi"},
        requires_approval=True,
    )

    # Approve as user
    approved = exec_engine.approve_task(
        task_id=task["id"],
        approver_identity=identity_user,
        approved=True,
        comment="Looks good",
    )
    assert approved["status"] == "approved"
    assert approved["approved_by"] == identity_user.actor_id

    # Now execute
    execution = exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
    assert execution["status"] == "completed"


# ---------------------------------------------------------------------------
# Permission enforcement
# ---------------------------------------------------------------------------

def test_create_task_enforces_permission(exec_engine, org_id, identity_agent, agent_id, capability_id):
    # No permission granted — create_task should deny.
    raised = False
    try:
        exec_engine.create_task(
            identity=identity_agent,
            workspace_id=None,
            capability_id=capability_id,
            name="Should fail",
            input_payload={"message": "hi"},
        )
    except PermissionError:
        raised = True
    assert raised is True, "Expected PermissionError when no permission granted"


# ---------------------------------------------------------------------------
# Tenant isolation
# ---------------------------------------------------------------------------

def test_tenant_isolation(org_id, exec_engine, identity_agent, agent_id, capability_id):
    """Tasks created in org A are not visible via org B's engine."""
    grant_execute(org_id, agent_id, capability_id)

    other_org_id = "org-other-isolation"
    other_engine = ExecutionEngine(other_org_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Org A task",
        input_payload={"message": "hi"},
    )

    other_tasks = other_engine.list_tasks()
    assert not any(t["id"] == task["id"] for t in other_tasks)


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

def test_idempotent_execution(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Idempotent",
        input_payload={"message": "idem"},
    )
    key = "idem-key-1"
    e1 = exec_engine.execute_task(identity=identity_agent, task_id=task["id"], idempotency_key=key)
    e2 = exec_engine.execute_task(identity=identity_agent, task_id=task["id"], idempotency_key=key)
    assert e1["id"] == e2["id"]


# ---------------------------------------------------------------------------
# Audit events
# ---------------------------------------------------------------------------

def test_audit_records_created(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    from agentos.audit import AuditExplorer
    explorer = AuditExplorer(org_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Audited task",
        input_payload={"message": "audit"},
    )

    events = explorer.list_events(action="task.create")
    assert any(e["resource_id"] == task["id"] for e in events)


# ---------------------------------------------------------------------------
# Workflow
# ---------------------------------------------------------------------------

def test_workflow_create_activate_list(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    from agentos.workflows import WorkflowEngine
    wf_engine = WorkflowEngine(org_id)
    wf = wf_engine.create_workflow(
        identity=identity_agent,
        workspace_id=None,
        name="Echo workflow",
        definition={"steps": [
            {"id": "s1", "capability_id": capability_id, "name": "Echo",
             "input_payload": {"message": "hi"}, "depends_on": []}
        ]},
    )
    assert wf["status"] == "draft"

    activated = wf_engine.activate_workflow(wf["id"], identity_agent)
    assert activated["status"] == "active"

    listed = wf_engine.list_workflows(status="active")
    assert any(w["id"] == wf["id"] for w in listed)


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

def test_webhook_create_and_list(exec_engine, org_id):
    from agentos.webhooks import WebhookManager
    wh = WebhookManager(org_id)
    created = wh.create_webhook(
        name="Test hook", url="https://example.com/hook",
        events=["task.completed", "execution.failed"],
    )
    assert created["id"]
    assert created["secret"]

    listed = wh.list_webhooks()
    assert any(w["id"] == created["id"] for w in listed)

    # Signature verification round-trip
    body = b'{"event":"test"}'
    expected = hmac.new(created["secret"].encode(), body, hashlib.sha256).hexdigest()
    assert WebhookManager.verify_signature(body, f"sha256={expected}", created["secret"]) is True
    assert WebhookManager.verify_signature(body, "sha256=wrong", created["secret"]) is False


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------

def test_replay(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    from agentos.replay import ReplayEngine
    replay = ReplayEngine(org_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Replay source",
        input_payload={"message": "replay"},
    )
    execution = exec_engine.execute_task(identity=identity_agent, task_id=task["id"])

    result = replay.replay_execution(
        identity=identity_agent,
        execution_id=execution["id"],
    )
    assert result["original_execution_id"] == execution["id"]
    assert result["new_execution"]["status"] in ("completed", "failed")


# ---------------------------------------------------------------------------
# Receipt tamper detection
# ---------------------------------------------------------------------------

def test_receipt_tamper_detected(exec_engine, org_id, identity_agent, agent_id, capability_id):
    grant_execute(org_id, agent_id, capability_id)

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name("Tamper test"),
        input_payload({"message": "x"}),
    )
    execution = exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
    receipt = exec_engine.generate_receipt(execution["id"])

    # Tamper with the stored payload
    with db.transaction() as conn:
        conn.execute(
            "UPDATE execution_receipts SET receipt_payload = ? WHERE id = ?",
            (json.dumps({"tampered": True}), receipt["receipt_id"]),
        )

    verified = exec_engine.verify_receipt(receipt["receipt_id"])
    assert verified["valid"] is False
    assert verified["hash_valid"] is False
