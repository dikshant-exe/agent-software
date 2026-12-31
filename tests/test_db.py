"""Tests for the database layer and append-only integrity triggers."""

import sqlite3

from agentos import db


def test_init_db_does_not_leave_transaction_open(db_conn):
    # executescript() manages its own transaction boundary in sqlite3.
    # Initialization must not leave transaction() trying to commit a closed one.
    db.init_db()
    assert db.get_connection().in_transaction is False


def test_init_db_creates_core_tables(db_conn):
    with db.cursor() as cur:
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = {row["name"] for row in cur.fetchall()}
    for expected in [
        "organizations", "users", "agents", "capabilities", "permissions",
        "policies", "tasks", "executions", "execution_receipts", "approvals",
        "audit_events", "api_keys", "webhooks", "webhook_deliveries",
        "usage_records", "sessions",
    ]:
        assert expected in tables, f"Missing table: {expected}"


def test_audit_events_trigger_blocks_update(db_conn):
    oid = "org-trigger-test"
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (oid, "O", "o", "free", "t", "t"),
        )
        conn.execute(
            "INSERT INTO audit_events (id, organization_id, actor_type, actor_id, action, resource_type, outcome, details, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("ev-1", oid, "user", "u-1", "x", "r", "success", "{}", "t"),
        )
    with db.cursor() as cur:
        cur.execute(
            "UPDATE audit_events SET outcome = 'tampered' WHERE id = 'ev-1'"
        )
    # The update should have raised / been rolled back by the trigger.
    # Re-fetch to confirm the value was NOT changed.
    with db.cursor() as cur:
        cur.execute("SELECT outcome FROM audit_events WHERE id = 'ev-1'")
        row = cur.fetchone()
    assert row["outcome"] == "success"


def test_execution_receipts_trigger_blocks_delete(db_conn):
    oid = "org-trigger-test-2"
    eid = "exec-trigger-test"
    rid = "receipt-trigger-test"
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (oid, "O", "o", "free", "t", "t"),
        )
        conn.execute(
            "INSERT INTO executions (id, task_id, organization_id, agent_id, capability_id, status, input_payload, started_at, correlation_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, "task-1", oid, "agent-1", "cap-1", "completed", "{}", "t", "corr-1", "t", "t"),
        )
        conn.execute(
            "INSERT INTO execution_receipts (id, execution_id, organization_id, agent_id, task_id, receipt_hash, receipt_payload, signature, algorithm, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, eid, oid, "agent-1", "task-1", "hash", "{}", "sig", "SHA256", "t"),
        )
    try:
        with db.transaction() as conn:
            conn.execute("DELETE FROM execution_receipts WHERE id = ?", (rid,))
        deleted = True
    except sqlite3.IntegrityError:
        deleted = False
    assert deleted is False, "Receipt deletion should be blocked by trigger"


def test_foreign_key_enforcement(db_conn):
    # Inserting a task for a non-existent agent should fail.
    oid = "org-fk-test"
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (oid, "O", "o", "free", "t", "t"),
        )
    try:
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO tasks (id, organization_id, agent_id, capability_id, name, input_payload, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("task-fk", oid, "no-such-agent", "no-such-cap", "x", "{}", "pending", "t", "t"),
            )
        fk_enforced = False
    except sqlite3.IntegrityError:
        fk_enforced = True
    assert fk_enforced is True, "Foreign keys should be enforced"
