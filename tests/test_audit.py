"""Tests for audit explorer (pure logic)."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.audit import AuditExplorer


def test_audit_explorer_instantiation():
    eng = AuditExplorer("org-1")
    assert eng.organization_id == "org-1"


def test_row_to_dict():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE audit_events (id TEXT, organization_id TEXT, actor_type TEXT, "
        "actor_id TEXT, action TEXT, resource_type TEXT, resource_id TEXT, outcome TEXT, "
        "details TEXT, ip_address TEXT, user_agent TEXT, correlation_id TEXT, created_at TEXT)"
    )
    conn.execute(
        "INSERT INTO audit_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("ev-1", "org-1", "user", "user-1", "task.create", "task", "task-1", "success",
         '{}', None, None, "corr-1", "t1"),
    )
    cur = conn.execute("SELECT * FROM audit_events WHERE id = 'ev-1'")
    row = cur.fetchone()
    d = AuditExplorer._row_to_dict(row)
    assert d["id"] == "ev-1"
    assert d["action"] == "task.create"
    assert d["outcome"] == "success"
