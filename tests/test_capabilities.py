"""Tests for capability registry."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.capabilities import CapabilityRegistry, CapabilityNotFoundError


class FakeCursor:
    pass


def test_capability_row_to_dict():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE capabilities (id TEXT, organization_id TEXT, name TEXT, slug TEXT, "
        "description TEXT, input_schema TEXT, output_schema TEXT, required_permissions TEXT, "
        "execution_constraints TEXT, version TEXT, status TEXT, is_mcp INTEGER, "
        "mcp_server_uri TEXT, error_definitions TEXT, documentation_url TEXT, "
        "created_at TEXT, updated_at TEXT)"
    )
    conn.execute(
        "INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("cap-1", "org-1", "Echo", "echo", "desc", '{"type":"object"}', '{"type":"object"}',
         '[]', '{}', "1.0.0", "active", 0, None, '[]', None, "t1", "t2"),
    )
    cur = conn.execute("SELECT * FROM capabilities WHERE id = 'cap-1'")
    row = cur.fetchone()
    d = CapabilityRegistry._row_to_dict(row)
    assert d["id"] == "cap-1"
    assert d["name"] == "Echo"
    assert d["slug"] == "echo"
    assert d["input_schema"] == {"type": "object"}
    assert d["status"] == "active"
    assert d["is_mcp"] is False


def test_generate_id():
    from agentos.security import generate_id
    id1 = generate_id()
    id2 = generate_id()
    assert id1 != id2
    assert len(id1) > 10
