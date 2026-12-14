"""Pluggable persistence for the registry.

`JsonStore` writes the registry to a JSON file on every mutation so
agent state survives restarts without a database dependency.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, List, Optional

from .models import Tool


class Store:
    """Persistence interface for registry tools."""

    def load(self) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def save(self, tools: List[Dict[str, Any]]) -> None:
        raise NotImplementedError


class JsonStore(Store):
    """File-backed JSON store."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def load(self) -> List[Dict[str, Any]]:
        with self._lock:
            if not os.path.exists(self.path):
                return []
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (json.JSONDecodeError, OSError):
                return []
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "tools" in data:
                return data["tools"]
            return []

    def save(self, tools: List[Dict[str, Any]]) -> None:
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"tools": tools}, fh, indent=2, sort_keys=True)
            os.replace(tmp, self.path)


def tool_to_dict(tool: Tool) -> Dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.input_schema,
        "output_schema": tool.output_schema,
        "version": tool.version,
        "tags": list(tool.tags),
    }


def tool_from_dict(data: Dict[str, Any]) -> Tool:
    return Tool(
        name=data["name"],
        description=data.get("description", ""),
        input_schema=data.get("input_schema", {}),
        output_schema=data.get("output_schema", {}),
        version=data.get("version", "1.0.0"),
        tags=tuple(data.get("tags", [])),
    )
