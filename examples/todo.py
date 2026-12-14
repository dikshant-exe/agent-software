"""Todo agent tool: in-memory task list for agents.

Typed contract for add / list / mark-done / delete. Kept in memory so
the example runs with zero dependencies; swap in a real store later.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["add", "list", "done", "delete"]},
        "id": {"type": "integer"},
        "title": {"type": "string"},
    },
    "required": ["op"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "title": {"type": "string"},
                    "done": {"type": "boolean"},
                },
                "required": ["id", "title", "done"],
                "additionalProperties": False,
            },
        },
        "id": {"type": ["integer", "null"]},
        "error": {"type": ["string", "null"]},
    },
    "required": ["ok"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="todo",
    description="Manage a simple in-memory todo list.",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)


class Todo:
    def __init__(self):
        self._items: List[Dict[str, Any]] = []
        self._next_id = 1
        self._lock = threading.RLock()

    def _find(self, id_: int) -> int:
        for i, item in enumerate(self._items):
            if item["id"] == id_:
                return i
        return -1

    def add(self, title: str) -> Dict[str, Any]:
        item = {"id": self._next_id, "title": title, "done": False}
        self._items.append(item)
        self._next_id += 1
        return {"ok": True, "items": [item], "id": item["id"], "error": None}

    def list(self) -> Dict[str, Any]:
        return {"ok": True, "items": list(self._items), "id": None, "error": None}

    def done(self, id_: int) -> Dict[str, Any]:
        with self._lock:
            i = self._find(id_)
            if i < 0:
                return {"ok": False, "items": [], "id": id_, "error": "not found"}
            self._items[i]["done"] = True
            return {"ok": True, "items": [self._items[i]], "id": id_, "error": None}

    def delete(self, id_: int) -> Dict[str, Any]:
        with self._lock:
            i = self._find(id_)
            if i < 0:
                return {"ok": False, "items": [], "id": id_, "error": "not found"}
            removed = self._items.pop(i)
            return {"ok": True, "items": [removed], "id": id_, "error": None}

    def handler(self, args: Dict[str, Any]) -> Dict[str, Any]:
        op = args.get("op")
        if op == "add":
            if not args.get("title"):
                return {"ok": False, "items": [], "id": None, "error": "title required"}
            return self.add(args["title"])
        if op == "list":
            return self.list()
        if op == "done":
            if "id" not in args:
                return {"ok": False, "items": [], "id": None, "error": "id required"}
            return self.done(args["id"])
        if op == "delete":
            if "id" not in args:
                return {"ok": False, "items": [], "id": None, "error": "id required"}
            return self.delete(args["id"])
        return {"ok": False, "items": [], "id": None, "error": "unknown op"}


TODO = Todo()


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    SchemaValidator(INPUT_SCHEMA).validate(args)
    return TODO.handler(args)
