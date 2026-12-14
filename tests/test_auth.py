"""Tests for authentication and identity."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos import security
from agentos.auth import (
    AuthError, Identity, authenticate_agent_api_key,
    authenticate_user_api_key, generate_api_key_placeholder,
)

# Note: These tests exercise pure functions. DB-backed auth tests require
# a test database fixture.


def test_generate_api_key_roundtrip():
    full_key, prefix, stored = security.generate_api_key()
    assert full_key.startswith(prefix)
    assert security.verify_api_key(full_key, stored)
    assert not security.verify_api_key("wrong_key", stored)


def test_constant_time_compare():
    assert security.constant_time_compare("abc", "abc")
    assert not security.constant_time_compare("abc", "abd")


def test_hash_secret_roundtrip():
    h, s = security.hash_secret("password123")
    assert security.verify_secret("password123", h, s)
    assert not security.verify_secret("wrong", h, s)


def test_receipt_hash():
    r1 = security.make_receipt_hash("payload")
    r2 = security.make_receipt_hash("payload")
    r3 = security.make_receipt_hash("different")
    assert r1 == r2
    assert r1 != r3


def test_signature_roundtrip():
    sig = security.sign_payload("data", "secret")
    assert security.verify_signature("data", sig, "secret")
    assert not security.verify_signature("data", sig, "wrong")


def test_identity_to_dict():
    ident = Identity(
        actor_type="agent",
        actor_id="agent-1",
        organization_id="org-1",
        workspace_id="ws-1",
        actor_name="Test Agent",
        scopes=["execute:capability"],
        auth_method="api_key",
    )
    d = ident.to_dict()
    assert d["actor_type"] == "agent"
    assert d["organization_id"] == "org-1"
    assert d["scopes"] == ["execute:capability"]


def test_is_expired():
    from agentos.security import is_expired
    import datetime
    past = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat()
    future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).isoformat()
    assert is_expired(past) is True
    assert is_expired(future) is False
    assert is_expired(None) is False
