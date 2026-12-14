"""Pytest configuration and shared fixtures for AgentOS tests.

Sets up an in-memory/temp SQLite database for each test and provides helper
fixtures for organizations, users, agents, capabilities, and identities.
"""

from __future__ import annotations

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agentos import config, db, security  # noqa: E402
from agentos.auth import Identity  # noqa: E402
from agentos.capabilities import CapabilityRegistry  # noqa: E402
from agentos.execution import ExecutionEngine  # noqa: E402


# ---------------------------------------------------------------------------
# Database fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def db_conn(tmp_db_path, monkeypatch):
    """Initialize a fresh SQLite DB and point config at it."""
    monkeypatch.setattr(config, "DB_PATH", tmp_db_path)
    db.init_db()
    yield db
    db.close_connection()


# ---------------------------------------------------------------------------
# Organization / workspace / user fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def org_id(db_conn):
    oid = security.generate_id()
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (oid, "Test Org", "test-org", "free", now, now),
        )
        conn.execute(
            "INSERT INTO workspaces (id, organization_id, name, slug, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (security.generate_id(), oid, "Default", "default", now, now),
        )
    return oid


@pytest.fixture
def user_id(db_conn, org_id):
    uid = security.generate_id()
    pw_hash, salt = security.hash_secret("testpass123")
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO users (id, organization_id, email, password_hash, name, role, is_active, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'owner', 1, ?, ?)",
            (uid, org_id, "user@example.com", f"{pw_hash}${salt}", "Test User", now, now),
        )
    return uid


@pytest.fixture
def agent_id(db_conn, org_id):
    aid = security.generate_id()
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO agents (id, organization_id, name, type, status, trust_score, created_at, updated_at) "
            "VALUES (?, ?, ?, 'service', 'active', 0.0, ?, ?)",
            (aid, org_id, "Test Agent", now, now),
        )
    return aid


@pytest.fixture
def identity_user(db_conn, org_id, user_id):
    return Identity(
        actor_type="user", actor_id=user_id, organization_id=org_id,
        workspace_id=None, actor_name="Test User", auth_method="password",
    )


@pytest.fixture
def identity_agent(db_conn, org_id, agent_id):
    return Identity(
        actor_type="agent", actor_id=agent_id, organization_id=org_id,
        workspace_id=None, actor_name="Test Agent", auth_method="api_key",
    )


# ---------------------------------------------------------------------------
# Capability fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def capability_id(db_conn, org_id):
    registry = CapabilityRegistry(org_id)
    cap = registry.create_capability(
        name="Echo",
        slug="echo",
        description="Echoes back a message",
        input_schema={"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]},
        output_schema={"type": "object", "properties": {"echoed": {"type": "string"}}, "required": ["echoed"]},
        required_permissions=[],
        execution_constraints={},
    )
    return cap["id"]


# ---------------------------------------------------------------------------
# Engine fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def exec_engine(db_conn, org_id):
    return ExecutionEngine(org_id)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_identity(actor_type="agent", actor_id="agent-x", org_id="org-x", **kwargs):
    return Identity(
        actor_type=actor_type, actor_id=actor_id, organization_id=org_id,
        workspace_id=kwargs.get("workspace_id"), actor_name=kwargs.get("actor_name"),
        scopes=kwargs.get("scopes", []), auth_method=kwargs.get("auth_method", "test"),
    )


__all__ = [
    "tmp_db_path", "db_conn", "org_id", "user_id", "agent_id",
    "identity_user", "identity_agent", "capability_id", "exec_engine",
    "make_identity",
]
