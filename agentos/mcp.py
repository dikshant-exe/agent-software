"""MCP (Model Context Protocol) server integration for AgentOS.

Exposes AgentOS capabilities as MCP tools so MCP-compatible clients
(Claude, Cursor, etc.) can discover and invoke agent capabilities
through the standard MCP interface.

Optional — enabled via FEATURE_MCP=true. Requires the `mcp` package.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from . import config
from .auth import Identity
from .capabilities import CapabilityRegistry
from .execution import ExecutionEngine, ApprovalRequiredError


class MCPServer:
    """Thin MCP server adapter around AgentOS.

    Implements the MCP tools/list and tools/call subset over stdio or
    an HTTP transport. The MCP client (e.g., Claude Desktop) connects
    to this server and can invoke AgentOS capabilities as MCP tools.
    """

    def __init__(self, organization_id: str, identity: Identity):
        self.organization_id = organization_id
        self.identity = identity
        self.registry = CapabilityRegistry(organization_id)
        self.execution = ExecutionEngine(organization_id)

    def list_tools(self) -> list[dict]:
        """Return MCP tools/list response — one tool per AgentOS capability."""
        tools = []
        for cap in self.registry.list_capabilities(status="active"):
            tools.append({
                "name": cap["slug"],
                "description": cap["description"],
                "inputSchema": cap["input_schema"],
            })
        return {"tools": tools}

    def call_tool(self, name: str, arguments: dict) -> dict:
        """MCP tools/call — invoke an AgentOS capability and return result."""
        try:
            cap = self.registry.get_capability_by_slug(name)
        except Exception:
            return {"error": f"Unknown capability: {name}"}

        # Check permissions
        from .permissions import PolicyEngine, require_permission
        engine = PolicyEngine(self.organization_id)
        try:
            require_permission(
                engine,
                self.identity,
                "execute",
                "capability",
                cap["id"],
                context={"capability_slug": cap["slug"]},
            )
        except Exception as exc:
            return {"error": f"Permission denied: {exc}"}

        # Create + execute task
        try:
            task = self.execution.create_task(
                identity=self.identity,
                workspace_id=None,
                capability_id=cap["id"],
                name=f"MCP: {cap['name']}",
                input_payload=arguments,
                idempotency_key=None,
            )
            execution = self.execution.execute_task(
                identity=self.identity,
                task_id=task["id"],
            )
        except ApprovalRequiredError as exc:
            return {"error": f"Approval required: {exc}"}
        except Exception as exc:  # noqa: BLE001
            return {"error": str(exc)}

        # Generate receipt
        try:
            receipt = self.execution.generate_receipt(execution["id"])
        except Exception:
            receipt = None

        return {
            "execution_id": execution["id"],
            "status": execution["status"],
            "output": execution["output_payload"],
            "error": execution["error_message"],
            "receipt": receipt,
        }

    def run_stdio(self) -> None:
        """Run the MCP server over stdio (JSON-RPC)."""
        import sys

        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                self._respond(None, None, {"code": -32700, "message": "Parse error"})
                continue

            method = msg.get("method")
            params = msg.get("params", {})
            msg_id = msg.get("id")

            if method == "initialize":
                self._respond(msg_id, None, {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "agentos-mcp", "version": "1.0.0"},
                })
            elif method == "tools/list":
                self._respond(msg_id, None, self.list_tools())
            elif method == "tools/call":
                name = params.get("name")
                arguments = params.get("arguments", {})
                result = self.call_tool(name, arguments)
                self._respond(msg_id, None, result)
            else:
                self._respond(msg_id, None, {"code": -32601, "message": "Method not found"})

    def _respond(self, msg_id: Any, error: Optional[dict], result: Any) -> None:
        response = {"jsonrpc": "2.0", "id": msg_id}
        if error:
            response["error"] = error
        else:
            response["result"] = result
        import sys
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


__all__ = ["MCPServer"]
