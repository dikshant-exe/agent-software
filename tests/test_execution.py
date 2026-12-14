"""Tests for execution engine and receipts (pure logic where possible)."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.security import make_receipt_hash, sign_payload, verify_signature, constant_time_compare
from agentos.execution import ExecutionEngine, ApprovalRequiredError


def test_receipt_hash_deterministic():
    import json
    p1 = make_receipt_hash(json.dumps({"a": 1}, sort_keys=True))
    p2 = make_receipt_hash(json.dumps({"a": 1}, sort_keys=True))
    assert p1 == p2


def test_signature_verify():
    sig = sign_payload("payload", "secret")
    assert verify_signature("payload", sig, "secret")
    assert not verify_signature("payload", sig, "wrong")


def test_execution_engine_instantiation():
    eng = ExecutionEngine("org-1")
    assert eng.organization_id == "org-1"


def test_approval_required_error():
    try:
        raise ApprovalRequiredError("needs approval")
    except ApprovalRequiredError as e:
        assert "approval" in str(e)
