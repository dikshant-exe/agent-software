"""Research agent: chains fetch -> todo via the gateway.

Example of an agent that uses multiple registered tools through a single
structured contract, handling errors at each step.
"""

from __future__ import annotations

from typing import Any, Dict

from agent_software.agent import Agent


class ResearchAgent:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.agent = Agent("research-agent", base_url)

    def research(self, url: str) -> Dict[str, Any]:
        """Fetch a URL and log a todo to summarize it."""
        steps: list[str] = []

        fetch_result = self.agent.run_tool("fetch", {"url": url, "timeout": 15})
        if not fetch_result.ok:
            return {
                "ok": False,
                "error": f"fetch failed: {fetch_result.error} ({fetch_result.error_code})",
                "steps": steps,
            }
        steps.append(f"fetched {url} -> status {fetch_result.data.get('status')}")
        text = fetch_result.data.get("text", "") or ""
        steps.append(f"retrieved {len(text)} characters")

        # Log a todo summarizing the fetch
        title = f"Summarize: {url}"
        todo_result = self.agent.run_tool("todo", {"op": "add", "title": title})
        if not todo_result.ok:
            return {
                "ok": False,
                "error": f"todo failed: {todo_result.error} ({todo_result.error_code})",
                "steps": steps,
            }
        steps.append(f"created todo id {todo_result.data.get('id')}")

        return {
            "ok": True,
            "url": url,
            "status": fetch_result.data.get("status"),
            "chars": len(text),
            "todo_id": todo_result.data.get("id"),
            "steps": steps,
            "history": self.agent.history,
        }
