"""Agent-native API gateway.

Validates agent calls against tool schemas, dispatches to registered
handlers, and returns structured results. Unknown tools and bad
inputs produce structured errors agents can act on.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, Optional

from .models import Call, Result, Tool
from .registry import Registry
from .schema import SchemaValidator, ValidationError

Handler = Callable[[Dict[str, Any]], Dict[str, Any]]


class Gateway:
    """Dispatch agent calls to tools with schema enforcement."""

    def __init__(self, registry: Registry, default_handler: Optional[Handler] = None):
        self.registry = registry
        self._handlers: Dict[str, Handler] = {}
        self._default_handler = default_handler
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Handler registration
    # ------------------------------------------------------------------

    def register_handler(self, tool_name: str, handler: Handler) -> None:
        """Attach a handler function to a tool name."""
        with self._lock:
            self._handlers[tool_name] = handler

    def unregister_handler(self, tool_name: str) -> bool:
        with self._lock:
            if tool_name in self._handlers:
                del self._handlers[tool_name]
                return True
            return False

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    def call(self, tool_name: str, args: Dict[str, Any], agent_id: Optional[str] = None) -> Result:
        """Validate input, run the handler, validate output, return Result."""
        tool = self.registry.get(tool_name)
        if tool is None:
            return Result(ok=False, error=f"Unknown tool: {tool_name}", error_code="tool_not_found", tool=tool_name)

        # Validate input against declared schema
        try:
            SchemaValidator(tool.input_schema).validate(args)
        except ValidationError as exc:
            return Result(
                ok=False,
                error=str(exc),
                error_code="invalid_input",
                tool=tool_name,
            )

        handler = self._handlers.get(tool_name) or self._default_handler
        if handler is None:
            return Result(
                ok=False,
                error=f"No handler registered for tool: {tool_name}",
                error_code="handler_not_found",
                tool=tool_name,
            )

        try:
            raw_output = handler(args)
            if not isinstance(raw_output, dict):
                return Result(
                    ok=False,
                    error="Handler did not return a dict",
                    error_code="invalid_output",
                    tool=tool_name,
                )
        except Exception as exc:  # pragma: no cover - handler faults
            return Result(
                ok=False,
                error=f"Handler error: {exc}",
                error_code="handler_error",
                tool=tool_name,
            )

        # Validate output against declared schema
        try:
            SchemaValidator(tool.output_schema).validate(raw_output)
        except ValidationError as exc:
            return Result(
                ok=False,
                error=str(exc),
                error_code="invalid_output",
                tool=tool_name,
            )

        return Result(ok=True, data=raw_output, tool=tool_name)

    def dispatch(self, call: Call) -> Result:
        """Dispatch a `Call` dataclass and return a `Result`."""
        return self.call(call.tool, call.args, agent_id=call.agent_id)

    def list_tools(self) -> list:
        return [t.name for t in self.registry.list()]
