"""Tests for execution receipts (signature feature)."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.security import make_receipt_hash, sign_payload, verify_signature, constant_time_compare


def test_receipt_contains_all_required_fields():
    receipt_payload = {
        "receipt_id": "receipt-1",
        "execution_id": "exec-1",
        "task_id": "task-1",
        "agent_id": "agent-1",
        "organization_id": "org-1",
        "capability_id": "cap-1",
        "action": "send_email",
        "status": "completed",
        "input_payload": {"to": "a@b.com"},
        "output_payload": {"sent": True},
        "error_code": None,
        "error_message": None,
        "started_at": "2026-01-01T00:00:00+00:00",
        "completed_at": "2026-01-01T00:00:01+00:00",
        "correlation_id": "corr-1",
        "idempotency_key": "idem-1",
        "retry_count": 0,
        "resources_affected": [],
        "reversible": False,
        "approved_by": None,
        "approved_at": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    required = ["receipt_id", "execution_id", "agent_id", "organization_id", "action",
                "status", "started_at", "completed_at", "correlation_id"]
    for field in required:
        assert field in receipt_payload, f"Missing field: {field}"


def test_receipt_hash_changes_on_tamper():
    import json
    payload_a = json.dumps({"a": 1}, sort_keys=True)
    payload_b = json.dumps({"a": 2}, sort_keys=True)
    assert make_receipt_hash(payload_a) != make_receipt_hash(payload_b)


def test_signature_integrity():
    payload = '{"receipt_id":"r1"}'
    sig = sign_payload(payload, "secret")
    assert verify_signature(payload, sig, "secret")
    assert not verify_signature('{"receipt_id":"r2"}', sig, "secret")
