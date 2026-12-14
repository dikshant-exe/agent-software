"""Web fetch agent tool: fetch a URL and return its text.

Agents get a typed contract for HTTP GET. No browser, no JS execution —
just raw response text with status code, so agents decide what to parse.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import Any, Dict

from agent_software.models import Tool
from agent_software.schema import SchemaValidator

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "url": {"type": "string"},
        "timeout": {"type": "integer", "minimum": 1, "maximum": 60},
    },
    "required": ["url"],
    "additionalProperties": False,
}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "url": {"type": "string"},
        "status": {"type": "integer"},
        "text": {"type": "string"},
        "error": {"type": ["string", "null"]},
    },
    "required": ["url", "status"],
    "additionalProperties": False,
}

TOOL = Tool(
    name="fetch",
    description="HTTP GET a URL and return status + text.",
    input_schema=INPUT_SCHEMA,
    output_schema=OUTPUT_SCHEMA,
)


def fetch(url: str, timeout: int = 10) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "agent-software/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            try:
                text = body.decode(resp.headers.get_content_charset() or "utf-8")
            except Exception:
                text = body.decode("utf-8", errors="replace")
            return {"url": url, "status": resp.status, "text": text, "error": None}
    except urllib.error.HTTPError as exc:
        try:
            text = exc.read().decode("utf-8", errors="replace")
        except Exception:
            text = ""
        return {"url": url, "status": exc.code, "text": text, "error": str(exc)}
    except Exception as exc:  # pragma: no cover - network faults
        return {"url": url, "status": 0, "text": "", "error": str(exc)}


def handler(args: Dict[str, Any]) -> Dict[str, Any]:
    SchemaValidator(INPUT_SCHEMA).validate(args)
    timeout = args.get("timeout", 10)
    return fetch(args["url"], timeout)
