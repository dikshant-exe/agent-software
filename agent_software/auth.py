"""Simple API-key auth + rate limiting for the gateway.

Middleware-style wrappers around the WSGI app. Not production-grade
security, but keeps random callers off an agent gateway until you add
real auth.
"""

from __future__ import annotations

import time
from typing import Callable, Dict, Optional

from werkzeug.wrappers import Request, Response  # type: ignore

try:  # werkzeug optional; fallback to raw environ
    _HAS_WERKZEUG = True
except Exception:  # pragma: no cover
    _HAS_WERKZEUG = False


class AuthMiddleware:
    """Require X-API-Key header matching one of the configured keys."""

    def __init__(self, app, keys: Optional[list] = None, exempt_paths: tuple = ("/tools", "/health")):
        self.app = app
        self.keys = set(keys or [])
        self.exempt_paths = exempt_paths

    def __call__(self, environ, start_response):
        if not self.keys:
            return self.app(environ, start_response)
        path = environ.get("PATH_INFO", "")
        if path in self.exempt_paths or path.startswith("/static"):
            return self.app(environ, start_response)
        key = environ.get("HTTP_X_API_KEY")
        if key not in self.keys:
            body = b'{"ok":false,"error":"unauthorized","error_code":"unauthorized"}'
            start_response("401 Unauthorized", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
            return [body]
        return self.app(environ, start_response)


class RateLimitMiddleware:
    """Token-bucket rate limit per IP (in-memory, resets on restart)."""

    def __init__(self, app, rate: int = 60, per: float = 60.0, exempt_paths: tuple = ("/health",)):
        self.app = app
        self.rate = rate
        self.per = per
        self.exempt_paths = exempt_paths
        self._buckets: Dict[str, list] = {}
        self._lock = __import__("threading").RLock()

    def _allow(self, ip: str) -> bool:
        now = time.time()
        with self._lock:
            window = self._buckets.setdefault(ip, [])
            window[:] = [t for t in window if now - t < self.per]
            if len(window) < self.rate:
                window.append(now)
                return True
            return False

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path in self.exempt_paths:
            return self.app(environ, start_response)
        ip = environ.get("REMOTE_ADDR", "unknown")
        if not self._allow(ip):
            body = b'{"ok":false,"error":"rate limited","error_code":"rate_limited"}'
            start_response("429 Too Many Requests", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
            return [body]
        return self.app(environ, start_response)
