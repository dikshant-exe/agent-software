"""Security utilities — hashing, tokens, signing, and constant-time comparison.

Uses only the Python standard library. No secrets are ever logged or
returned to frontend code.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Optional


def generate_id() -> str:
    """Generate a URL-safe unique identifier."""
    return secrets.token_urlsafe(24)


def hash_secret(secret: str, salt: Optional[str] = None) -> tuple[str, str]:
    """Hash a secret using PBKDF2-HMAC-SHA256. Returns (hash, salt)."""
    if salt is None:
        salt = os.urandom(16).hex()
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        secret.encode("utf-8"),
        bytes.fromhex(salt),
        210_000,
    )
    return derived.hex(), salt


def verify_secret(secret: str, expected_hash: str, salt: str) -> bool:
    """Verify a secret against a stored hash and salt."""
    derived, _ = hash_secret(secret, salt)
    return constant_time_compare(derived, expected_hash)


def constant_time_compare(a: str, b: str) -> bool:
    """Constant-time string comparison to prevent timing attacks."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def generate_token(length: int = 32) -> str:
    """Generate a cryptographically random token."""
    return secrets.token_urlsafe(length)


def generate_api_key() -> tuple[str, str, str]:
    """Generate an API key. Returns (full_key, prefix, hash).

    The full key is only shown once at creation time.
    """
    prefix = "agentos_live_"
    secret_part = secrets.token_urlsafe(32)
    full_key = f"{prefix}{secret_part}"
    key_hash, salt = hash_secret(full_key)
    return full_key, prefix, f"{key_hash}${salt}"


def verify_api_key(full_key: str, stored: str) -> bool:
    """Verify an API key against stored 'hash$salt'."""
    try:
        key_hash, salt = stored.split("$", 1)
    except ValueError:
        return False
    return verify_secret(full_key, key_hash, salt)


def sign_payload(payload: str, secret: str) -> str:
    """Create an HMAC-SHA256 signature for a payload."""
    return hmac.new(
        secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_signature(payload: str, signature: str, secret: str) -> bool:
    """Verify an HMAC-SHA256 signature."""
    expected = sign_payload(payload, secret)
    return constant_time_compare(signature, expected)


def make_receipt_hash(receipt_payload: str) -> str:
    """Create a content-addressable hash for an execution receipt."""
    return hashlib.sha256(receipt_payload.encode("utf-8")).hexdigest()


def current_timestamp() -> str:
    """ISO-8601 UTC timestamp."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def parse_timestamp(value: Optional[str]):
    """Parse an ISO-8601 timestamp."""
    from datetime import datetime, timezone

    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def is_expired(expires_at: Optional[str]) -> bool:
    """Check if an ISO-8601 expiry timestamp has passed."""
    from datetime import datetime, timezone

    if not expires_at:
        return False
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) > expiry
    except ValueError:
        return True


__all__ = [
    "generate_id",
    "hash_secret",
    "verify_secret",
    "constant_time_compare",
    "generate_token",
    "generate_api_key",
    "verify_api_key",
    "sign_payload",
    "verify_signature",
    "make_receipt_hash",
    "current_timestamp",
    "parse_timestamp",
    "is_expired",
]
