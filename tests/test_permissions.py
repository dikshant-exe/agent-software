"""Tests for permissions engine (pure logic)."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.permissions import PolicyEngine, PermissionError, security_expired


def test_policy_engine_instantiation():
    eng = PolicyEngine("org-1")
    assert eng.organization_id == "org-1"


def test_security_expired():
    from datetime import datetime, timezone
    past = (datetime.now(timezone.utc) - __import__("datetime").timedelta(days=1)).isoformat()
    future = (datetime.now(timezone.utc) + __import__("datetime").timedelta(days=1)).isoformat()
    assert security_expired({"expires_at": past}) is True
    assert security_expired({"expires_at": future}) is False
    assert security_expired({}) is False


def test_permission_error():
    try:
        raise PermissionError("denied")
    except PermissionError as e:
        assert "denied" in str(e)
