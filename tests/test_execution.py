"""Tests for execution engine retry behavior and execution flow."""

import json

from agentos import db, security
from agentos.auth import Identity
from agentos.capabilities import CapabilityRegistry
from agentos.execution import ExecutionEngine, ApprovalRequiredError


def test_retry_counts_persisted(db_conn, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", ":memory:")
    db.init_db()
    org_id = security.generate_id()
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (org_id, "O", "o", "free", now, now),
        )
        conn.execute(
            "INSERT INTO agents (id, organization_id, name, type, status, trust_score, created_at, updated_at) "
            "VALUES (?, ?, ?, 'service', 'active', 0.0, ?, ?)",
            ("agent-1", org_id, "Agent", now, now),
        )
        conn.execute(
            "INSERT INTO capabilities (id, organization_id, name, slug, description, input_schema, output_schema, required_permissions, execution_constraints, version, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("cap-1", org_id, "Failing", "failing", "d", "{}", "{}", "[]", "{}", "1.0.0", "active", now, now),
        )

    engine = ExecutionEngine(org_id)
    ident = Identity(actor_type="agent", actor_id="agent-1", organization_id=org_id)

    # Create a task for a capability that has no runner -> always fails.
    task = engine.create_task(
        identity=ident,
        workspace_id=None,
        capability_id="cap-1",
        name="Fails",
        input_payload={},
    )
    assert task["status"] == "approved"

    # max_retries is 3 (default in execute_task). Execution will attempt
    # 4 times total then fail.
    try:
        engine.execute_task(identity=ident, task_id=task["id"])
    except Exception:
        pass  # expected to fail

    execution = engine.get_execution(task_id=task["id"]) if False else None
    # Fetch the execution for this task.
    executions = engine.list_executions(task_id=task["id"])
    assert len(executions) == 1
    exec_row = executions[0]
    assert exec_row["status"] == "failed"
    assert exec_row["retry_count"] == 3  # max_retries default
    assert exec_row["error_code"] == "execution_error"


def test_receipt_tamper_detected_via_engine(exec_engine, org_id, identity_agent, agent_id, capability_id):
    from agentos.execution import ExecutionEngine
    # Grant permission.
    from agentos import db as db_module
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
            "INSERT INTO policies (id, organization_id, name, subject_type, subject_id, permission_id, effect, conditions, expires_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'allow', '{}', ?, ?, ?)",
            (policy_id, org_id, "Agent can execute echo", "agent", agent_id, perm_id, now, now, now),
        )

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Tamper",
        input_payload={"message": "x"},
    )
    execution = exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
    receipt = exec_engine.generate_receipt(execution["id"])

    # Tamper with the stored payload directly.
    with db.transaction() as conn:
        conn.execute(
            "UPDATE execution_receipts SET receipt_payload = ? WHERE id = ?",
            (json.dumps({"tampered": True}), receipt["receipt_id"]),
        )

    verified = exec_engine.verify_receipt(receipt["receipt_id"])
    assert verified["valid"] is False
    assert verified["hash_valid"] is False


def test_approval_enforcement_blocks_execution(exec_engine, org_id, identity_agent, agent_id, capability_id):
    from agentos import db as db_module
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
            "INSERT INTO policies (id, organization_id, name, subject_type, subject_id, permission_id, effect, conditions, expires_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'allow', '{}', ?, ?, ?)",
            (policy_id, org_id, "Agent can execute echo", "agent", agent_id, perm_id, now, now, now),
        )

    task = exec_engine.create_task(
        identity=identity_agent,
        workspace_id=None,
        capability_id=capability_id,
        name="Pending",
        input_payload={"message": "hi"},
        requires_approval=True,
    )
    assert task["status"] == "pending"

    try:
        exec_engine.execute_task(identity=identity_agent, task_id=task["id"])
        assert False, "Expected ApprovalRequiredError"
    except ApprovalRequiredError:
        pass
