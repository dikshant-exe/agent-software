"""Agent memory: short-term conversation + long-term fact store.

Agents can remember previous calls, outcomes, and arbitrary facts so
multi-step workflows stay coherent across restarts.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class MemoryEntry:
    def __init__(self, role: str, content: Any, metadata: Optional[Dict] = None):
        self.role = role
        self.content = content
        self.ts = datetime.now(timezone.utc).isoformat()
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "role": self.role,
            "content": self.content,
            "ts": self.ts,
            "metadata": self.metadata,
        }


class Memory:
    def __init__(self, path: Optional[str] = None, max_entries: int = 1000):
        self.path = path
        self.max_entries = max_entries
        self._entries: List[MemoryEntry] = []
        self._facts: Dict[str, Any] = {}
        self._lock = threading.RLock()
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            self._load()

    # ------------------------------------------------------------------
    # conversation
    # ------------------------------------------------------------------

    def add(self, role: str, content: Any, metadata: Optional[Dict] = None) -> None:
        entry = MemoryEntry(role, content, metadata)
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self.max_entries:
                self._entries = self._entries[-self.max_entries :]
        self._persist()

    def recent(self, n: int = 10) -> List[Dict[str, Any]]:
        with self._lock:
            return [e.to_dict() for e in self._entries[-n:]]

    def history(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [e.to_dict() for e in self._entries]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
        self._persist()

    # ------------------------------------------------------------------
    # facts (long-term)
    # ------------------------------------------------------------------

    def set_fact(self, key: str, value: Any) -> None:
        with self._lock:
            self._facts[key] = value
        self._persist()

    def get_fact(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._facts.get(key, default)

    def facts(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._facts)

    # ------------------------------------------------------------------
    # persistence
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        if not self.path:
            return
        tmp = self.path + ".tmp"
        payload = {
            "entries": [e.to_dict() for e in self._entries],
            "facts": self._facts,
        }
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        os.replace(tmp, self.path)

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            self._entries = [
                MemoryEntry(e["role"], e["content"], e.get("metadata"))
                for e in payload.get("entries", [])
            ]
            self._facts = payload.get("facts", {})
        except Exception:
            self._entries = []
            self._facts = {}
