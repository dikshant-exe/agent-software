"""Filesystem agent tool: read and write text files inside a base dir.

Every path is resolved against `base_dir` and must not escape it. Agents
get a typed contract: read(path) -> content, write(path, content) -> ok.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

READ_SCHEMA = {
    "type": "object",
    "properties": {"path": {"type": "string"}},
    "required": ["path"],
    "additionalProperties": False,
}

WRITE_SCHEMA = {
    "type": "object",
    "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
    "required": ["path", "content"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "content": {"type": ["string", "null"]}, "path": {"type": "string"}},
    "required": ["ok", "path"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="filesystem",
    description="Read and write text files inside a sandboxed base directory.",
    input_schema={
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": ["read", "write"]},
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["op", "path"],
        "additionalProperties": False,
    },
    output_schema=OUTPUT_SCHEMA,
)


class Filesystem:
    def __init__(self, base_dir: str):
        self.base = os.path.abspath(base_dir)
        os.makedirs(self.base, exist_ok=True)

    def _resolve(self, path: str) -> str:
        target = os.path.abspath(os.path.join(self.base, path))
        if not (target == self.base or target.startswith(self.base + os.sep)):
            raise ValueError("Path escapes base directory")
        return target

    def read(self, path: str) -> Dict[str, Any]:
        target = self._resolve(path)
        if not os.path.isfile(target):
            return {"ok": False, "content": None, "path": path}
        with open(target, "r", encoding="utf-8") as fh:
            return {"ok": True, "content": fh.read(), "path": path}

    def write(self, path: str, content: str) -> Dict[str, Any]:
        target = self._resolve(path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(content)
        return {"ok": True, "content": None, "path": path}

    def handler(self, args: Dict[str, Any]) -> Dict[str, Any]:
        op = args.get("op")
        path = args.get("path", "")
        if op == "read":
            return self.read(path)
        if op == "write":
            return self.write(path, args.get("content", ""))
        return {"ok": False, "content": None, "path": path}


def make_handler(base_dir: str):
    fs = Filesystem(base_dir)
    return fs.handler
