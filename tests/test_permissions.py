"""Tests for the permissions engine (RBAC + ABAC, fail-closed).

These tests exercise PolicyEngine directly against a fresh SQLite database
per test, covering allow, deny-override, user/agent/role policies, ABAC
conditions, expiry, wildcards, manage permission, cross-organization
denial, and missing-permission denial.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agentos import config, db, security  # noqa: E402
from agentos.auth import Identity  # noqa: E402
from agentos.permissions import (  # noqa: E402
    PermissionError,
    PolicyEngine,
    require_permission,
)


# ---------------------------------------------------------------------------
# Database fixture (fresh temp file per test)
# ---------------------------------------------------------------------------

@pytest.fixture
def db_conn(tmp_path, monkeypatch):
    db_path = str(tmp_path / "perm.db")
    monkeypatch.setattr(config, "DB_PATH", db_path)
    db.init_db()
    yield db
    db.close_connection()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _seed_org(conn, org_id):
    now = security.current_timestamp()
    conn.execute(
        "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (org_id, "Org", "org", "free", now, now),
    )


def _seed_permission(conn, org_id, slug, resource_type, action):
    pid = security.generate_id()
    now = security.current_timestamp()
    conn.execute(
        "INSERT INTO permissions (id, organization_id, name, slug, resource_type, action, conditions, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (pid, org_id, slug, slug, resource_type, action, "{}", now),
    )
    return pid


def _seed_policy(conn, org_id, subject_type, subject_id, permission_id, effect, expires_at=None):
    pid = security.generate_id()
    now = security.current_timestamp()
    conn.execute(
        "INSERT INTO policies (id, organization_id, name, subject_type, subject_id, permission_id, effect, conditions, expires_at, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (pid, org_id, "pol", subject_type, subject_id, permission_id, effect, "{}", expires_at, now, now),
    )


def _identity(actor_type, actor_id, org_id, roles=None):
    return Identity(
        actor_type=actor_type, actor_id=actor_id, organization_id=org_id,
        actor_name=actor_id, auth_method="test", roles=roles or [],
    )


# ---------------------------------------------------------------------------
# Allow policies
# ---------------------------------------------------------------------------

def test_allow_policy_agent(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is True


def test_allow_policy_user(db_conn):
    org_id = security.generate_id()
    user_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "read-task", "task", "read")
        _seed_policy(conn, org_id, "user", user_id, perm_id, "allow")

    engine = PolicyEngine(org_id)
    ident = _identity("user", user_id, org_id)
    assert engine.can(ident, "read", "task") is True


# ---------------------------------------------------------------------------
# Deny override
# ---------------------------------------------------------------------------

def test_deny_override(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "deny")

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is False


# ---------------------------------------------------------------------------
# Role policies
# ---------------------------------------------------------------------------

def test_role_policy(db_conn):
    org_id = security.generate_id()
    user_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "read-task", "task", "read")
        _seed_policy(conn, org_id, "role", "owner", perm_id, "allow")

    engine = PolicyEngine(org_id)
    ident = _identity("user", user_id, org_id, roles=["owner"])
    assert engine.can(ident, "read", "task") is True

    ident2 = _identity("user", security.generate_id(), org_id, roles=["member"])
    assert engine.can(ident2, "read", "task") is False


# ---------------------------------------------------------------------------
# ABAC conditions
# ---------------------------------------------------------------------------

def test_abac_condition_match(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")
        conn.execute(
            "UPDATE permissions SET conditions = ? WHERE id = ?",
            ('{"resource_type": ["capability"]}', perm_id),
        )

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is True


def test_abac_condition_mismatch(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")
        conn.execute(
            "UPDATE permissions SET conditions = ? WHERE id = ?",
            ('{"workspace_id": ["ws-other"]}', perm_id),
        )

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id, workspace_id="ws-current")
    assert engine.can(ident, "execute", "capability") is False


# ---------------------------------------------------------------------------
# Expired policies
# ---------------------------------------------------------------------------

def test_expired_policy_denied(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow", expires_at=past)

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is False


def test_unexpired_policy_allowed(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow", expires_at=future)

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is True


# ---------------------------------------------------------------------------
# Wildcard resources and manage permission
# ---------------------------------------------------------------------------

def test_wildcard_resource_type(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "manage-all", "*", "manage")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is True
    assert engine.can(ident, "read", "task") is True
    assert engine.can(ident, "approve", "approval") is True


def test_manage_permission_matches_any_action(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "manage-cap", "capability", "manage")
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is True
    assert engine.can(ident, "read", "capability") is True
    assert engine.can(ident, "revoke", "capability") is True


# ---------------------------------------------------------------------------
# Cross-organization denial
# ---------------------------------------------------------------------------

def test_cross_organization_denied(db_conn):
    org_a = security.generate_id()
    org_b = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_a)
        _seed_org(conn, org_b)
        perm_id = _seed_permission(conn, org_a, "exec-cap", "capability", "execute")
        _seed_policy(conn, org_a, "agent", agent_id, perm_id, "allow")

    engine = PolicyEngine(org_b)  # different org — policies not loaded
    ident = _identity("agent", agent_id, org_b)
    assert engine.can(ident, "execute", "capability") is False


# ---------------------------------------------------------------------------
# Missing permission denial (fail closed)
# ---------------------------------------------------------------------------

def test_missing_permission_denied(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is False


def test_require_permission_raises(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    with pytest.raises(PermissionError):
        require_permission(engine, ident, "execute", "capability")


# ---------------------------------------------------------------------------
# Cache correctness: fresh engine reflects DB changes
# ---------------------------------------------------------------------------

def test_policy_change_reflected_on_new_engine(db_conn):
    org_id = security.generate_id()
    agent_id = security.generate_id()
    with db.transaction() as conn:
        _seed_org(conn, org_id)
        perm_id = _seed_permission(conn, org_id, "exec-cap", "capability", "execute")

    engine = PolicyEngine(org_id)
    ident = _identity("agent", agent_id, org_id)
    assert engine.can(ident, "execute", "capability") is False  # no policy yet

    with db.transaction() as conn:
        _seed_policy(conn, org_id, "agent", agent_id, perm_id, "allow")

    # New engine instance reloads from DB.
    engine2 = PolicyEngine(org_id)
    assert engine2.can(ident, "execute", "capability") is True
