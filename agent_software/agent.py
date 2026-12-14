"""Base agent: plans and executes calls against the agent gateway.

An agent here is a small loop: it decides which tool to call, validates
the result, and either answers or retries/self-corrects using the
structured error_code the gateway returns.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from agent_software.models import Result


class Agent:
    """Minimal agent backed by the agent gateway HTTP API."""

    def __init__(self, name: str, base_url: str = "http://127.0.0.1:8765"):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.history: List[Dict[str, Any]] = []

    def call(self, tool: str, args: Dict[str, Any]) -> Result:
        payload = json.dumps({"tool": tool, "args": args}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/call",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            return Result(
                ok=False,
                error=f"HTTP {exc.code}: {body}",
                error_code="http_error",
                tool=tool,
            )
        except Exception as exc:  # pragma: no cover - network faults
            return Result(
                ok=False, error=str(exc), error_code="network_error", tool=tool
            )

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return Result(
                ok=False, error="Gateway returned non-JSON", error_code="parse_error", tool=tool
            )

        result = Result(
            ok=data.get("ok", False),
            data=data.get("data"),
            error=data.get("error"),
            error_code=data.get("error_code"),
            tool=data.get("tool", tool),
        )
        self.history.append({"tool": tool, "args": args, "result": result.to_dict()})
        return result

    def run_tool(self, tool: str, args: Dict[str, Any], max_retries: int = 2) -> Result:
        """Call a tool; on invalid_input, surface the error so the agent can fix args."""
        result = self.call(tool, args)
        attempts = 0
        while not result.ok and result.error_code == "invalid_input" and attempts < max_retries:
            attempts += 1
            # In a real agent this is where an LLM rewrites args. Here we just re-attempt once
            # with the same args to demonstrate the structured-retry contract.
            result = self.call(tool, args)
        return result
