"""Basic metrics for the gateway: call counts, errors, latency per tool.

Exposed via GET /metrics (plain text, Prometheus-ish).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Callable, Dict, List, Tuple


class Metrics:
    def __init__(self):
        self._lock = threading.RLock()
        self._calls: Dict[str, int] = defaultdict(int)
        self._errors: Dict[str, int] = defaultdict(int)
        self._latency_sum: Dict[str, float] = defaultdict(float)
        self._latency_count: Dict[str, int] = defaultdict(int)
        self._total_calls = 0
        self._total_errors = 0
        self._started_at = time.time()

    def record(self, tool: str, ok: bool, seconds: float) -> None:
        with self._lock:
            self._calls[tool] += 1
            self._total_calls += 1
            if not ok:
                self._errors[tool] += 1
                self._total_errors += 1
            self._latency_sum[tool] += seconds
            self._latency_count[tool] += 1

    def snapshot(self) -> Dict:
        with self._lock:
            tools = {}
            for tool in self._calls:
                cnt = self._latency_count[tool]
                avg = self._latency_sum[tool] / cnt if cnt else 0.0
                tools[tool] = {
                    "calls": self._calls[tool],
                    "errors": self._errors[tool],
                    "avg_latency_ms": round(avg * 1000, 2),
                }
            return {
                "total_calls": self._total_calls,
                "total_errors": self._total_errors,
                "uptime_seconds": round(time.time() - self._started_at, 2),
                "tools": tools,
            }

    def prometheus(self) -> str:
        snap = self.snapshot()
        lines = [
            "# HELP agent_gateway_total_calls Total gateway calls",
            "# TYPE agent_gateway_total_calls counter",
            f'agent_gateway_total_calls {snap["total_calls"]}',
            "# HELP agent_gateway_total_errors Total gateway errors",
            "# TYPE agent_gateway_total_errors counter",
            f'agent_gateway_total_errors {snap["total_errors"]}',
            "# HELP agent_gateway_uptime_seconds Uptime in seconds",
            "# TYPE agent_gateway_uptime_seconds gauge",
            f'agent_gateway_uptime_seconds {snap["uptime_seconds"]}',
        ]
        for tool, m in snap["tools"].items():
            lines.append(f'agent_gateway_tool_calls{{tool="{tool}"}} {m["calls"]}')
            lines.append(f'agent_gateway_tool_errors{{tool="{tool}"}} {m["errors"]}')
            lines.append(f'agent_gateway_tool_avg_latency_ms{{tool="{tool}"}} {m["avg_latency_ms"]}')
        return "\n".join(lines) + "\n"


class MetricsMiddleware:
    """WSGI middleware that records per-tool metrics and exposes /metrics."""

    def __init__(self, app, metrics: Metrics):
        self.app = app
        self.metrics = metrics

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        method = environ.get("REQUEST_METHOD", "")

        if path == "/metrics" and method == "GET":
            text = self.metrics.prometheus()
            body = text.encode("utf-8")
            start_response(
                "200 OK",
                [("Content-Type", "text/plain; version=0.0.4"), ("Content-Length", str(len(body)))],
            )
            return [body]

        tool = path.strip("/").split("/")[-1] or "unknown"
        captured: Dict[str, object] = {"status": "200 OK", "ok": True}

        def instrumented_start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["ok"] = status.startswith("2")
            return start_response(status, headers, exc_info)

        start = time.time()
        result = self.app(environ, instrumented_start_response)
        seconds = time.time() - start

        # Consume the iterable so we record after response fully built
        body = b"".join(result)
        self.metrics.record(tool, captured["ok"], seconds)

        def new_start_response(status, headers, exc_info=None):
            return start_response(status, headers, exc_info)

        return [body]
