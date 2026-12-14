"""Capability registry: agents register tools, other agents discover them.

Thread-safe, in-memory by default; persisted through a pluggable store.
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

from .models import Tool


class Registry:
    """Holds the catalog of agent-invocable tools."""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._lock = threading.RLock()

    def register(self, tool: Tool) -> None:
        """Register (or overwrite) a tool capability."""
        with self._lock:
            self._tools[tool.name] = tool

    def unregister(self, name: str) -> bool:
        """Remove a tool by name. Returns True if removed."""
        with self._lock:
            if name in self._tools:
                del self._tools[name]
                return True
            return False

    def get(self, name: str) -> Optional[Tool]:
        """Return a registered tool, or None."""
        with self._lock:
            return self._tools.get(name)

    def list(self) -> List[Tool]:
        """Return all registered tools."""
        with self._lock:
            return list(self._tools.values())

    def names(self) -> List[str]:
        """Return all registered tool names."""
        with self._lock:
            return list(self._tools.keys())

    def contains(self, name: str) -> bool:
        with self._lock:
            return name in self._tools

    def __len__(self) -> int:
        with self._lock:
            return len(self._tools)
