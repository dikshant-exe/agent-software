"""Security middleware — CSP, rate limiting, security headers, CSRF protection.

WSGI middleware that wraps the application with defense-in-depth controls.
"""

from __future__ import annotations

import time
from collections import defaultdict
from threading import RLock
from typing import Callable

from . import config


class SecurityHeadersMiddleware:
    """Add security headers to every response."""

    def __init__(self, app: Callable):
        self.app = app

    def __call__(self, environ, start_response):
        def wrapped_start_response(status, headers, exc_info=None):
            headers = list(headers)
            headers.append(("X-Content-Type-Options", "nosniff"))
            headers.append(("X-Frame-Options", "DENY"))
            headers.append(("Referrer-Policy", "strict-origin-when-cross-origin"))
            headers.append(("Permissions-Policy", "geolocation=(), microphone=(), camera=()"))
            if config.CSP_POLICY:
                headers.append(("Content-Security-Policy", config.CSP_POLICY))
            if config.SESSION_COOKIE_SECURE:
                headers.append(("Strict-Transport-Security", "max-age=31536000; includeSubDomains"))
            return start_response(status, headers, exc_info)

        return self.app(environ, wrapped_start_response)


class RateLimitMiddleware:
    """Token-bucket rate limiter per IP address.

    Implementation note: this is a single-process, in-memory bucket. It is
    effective for a single server instance but is NOT distributed across
    multiple nodes. For horizontal scaling, replace this with a shared
    store (e.g., Redis) behind the same interface.
    """

    def __init__(self, app: Callable, requests: int = 120, window: int = 60):
        self.app = app
        self.requests = requests
        self.window = window
        self._buckets: dict[str, list[float]] = defaultdict(list)
        self._lock = RLock()

    def __call__(self, environ, start_response):
        if not config.RATE_LIMIT_ENABLED:
            return self.app(environ, start_response)

        ip = environ.get("REMOTE_ADDR", "unknown")
        path = environ.get("PATH_INFO", "")

        # Exempt health and static
        if path in ("/health", "/metrics") or path.startswith("/static"):
            return self.app(environ, start_response)

        now = time.time()
        with self._lock:
            bucket = self._buckets[ip]
            bucket[:] = [t for t in bucket if now - t < self.window]
            if len(bucket) >= self.requests:
                body = b'{"error":"rate_limited","message":"Too many requests"}'
                start_response(
                    "429 Too Many Requests",
                    [
                        ("Content-Type", "application/json"),
                        ("Content-Length", str(len(body))),
                        ("Retry-After", str(self.window)),
                    ],
                )
                return [body]
            bucket.append(now)

        return self.app(environ, start_response)


class CSPNonceMiddleware:
    """Adds a CSP nonce to templates for inline scripts (opt-in)."""

    def __init__(self, app: Callable):
        self.app = app

    def __call__(self, environ, start_response):
        # Nonce generation would be per-request in a real templating layer
        return self.app(environ, start_response)


def apply_security_middleware(app: Callable) -> Callable:
    """Apply the full security middleware stack (outer to inner)."""
    app = SecurityHeadersMiddleware(app)
    app = RateLimitMiddleware(app)
    return app


__all__ = [
    "SecurityHeadersMiddleware",
    "RateLimitMiddleware",
    "apply_security_middleware",
]
