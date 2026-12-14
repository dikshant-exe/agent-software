"""Data models for agent-built software.

Everything here is deliberately small and explicit: no magic ORM, no
hidden serialization. Agents consume plain dataclasses and dicts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class Tool:
    """A single capability an agent can invoke.

    `input_schema` and `output_schema` are JSON Schema draft-07 dicts.
    The gateway enforces them on every call.
    """

    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    version: str = "1.0.0"
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Agent:
    """An agent registered in the system."""

    id: str
    name: str
    capabilities: tuple[str, ...] = field(default_factory=tuple)  # tool names it may call
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass(frozen=True)
class Call:
    """An inbound agent call awaiting dispatch."""

    tool: str
    args: Dict[str, Any]
    agent_id: Optional[str] = None
    idempotency_key: Optional[str] = None


@dataclass(frozen=True)
class Result:
    """Structured result returned to an agent."""

    ok: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    tool: Optional[str] = None
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "data": self.data,
            "error": self.error,
            "error_code": self.error_code,
            "tool": self.tool,
            "ts": self.ts,
        }
