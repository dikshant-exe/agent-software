"""Tests for security utilities."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agentos.security import (
    generate_id, hash_secret, verify_secret, constant_time_compare,
    generate_token, generate_api_key, verify_api_key, sign_payload,
    verify_signature, make_receipt_hash, current_timestamp, parse_timestamp,
    is_expired,
)


def test_security_utils():
    assert len(generate_id()) > 0
    h, s = hash_secret("pw")
    assert verify_secret("pw", h, s)
    assert not verify_secret("wrong", h, s)
    assert constant_time_compare("a", "a")
    assert not constant_time_compare("a", "b")
    t = generate_token()
    assert len(t) > 0
    fk, pre, stored = generate_api_key()
    assert fk.startswith(pre)
    assert verify_api_key(fk, stored)
    sig = sign_payload("data", "secret")
    assert verify_signature("data", sig, "secret")
    rh = make_receipt_hash("x")
    assert len(rh) == 64
    ts = current_timestamp()
    assert parse_timestamp(ts) is not None
