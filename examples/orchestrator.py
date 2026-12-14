"""Orchestrator agent: chains calculate + todo + fetch in one workflow.

Demonstrates that software built for agents is composable — tools are
discoverable, typed, and return structured errors an orchestrator can
handle without guesswork.
"""

from __future__ import annotations

from typing import Any, Dict

from agent_software.agent import Agent


class Orchestrator:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.agent = Agent("orchestrator", base_url)

    def run(self, url: str, expression: str, note: str) -> Dict[str, Any]:
        steps: list[str] = []
        results: dict[str, Any] = {}

        # 1. Calculate something
        calc = self.agent.run_tool("calculate", {"expression": expression})
        if not calc.ok:
            return {
                "ok": False,
                "error": f"calculate failed: {calc.error} ({calc.error_code})",
                "steps": steps,
            }
        steps.append(f"calculate {expression} = {calc.data.get('result')}")
        results["calculation"] = calc.data

        # 2. Fetch a URL
        fetched = self.agent.run_tool("fetch", {"url": url, "timeout": 15})
        if not fetched.ok:
            return {
                "ok": False,
                "error": f"fetch failed: {fetched.error} ({fetched.error_code})",
                "steps": steps,
            }
        steps.append(f"fetch {url} -> status {fetched.data.get('status')}")
        results["fetch"] = fetched.data

        # 3. Log the outcome as a todo
        logged = self.agent.run_tool("todo", {"op": "add", "title": note})
        if not logged.ok:
            return {
                "ok": False,
                "error": f"todo failed: {logged.error} ({logged.error_code})",
                "steps": steps,
            }
        steps.append(f"todo id {logged.data.get('id')}: {note}")
        results["todo"] = logged.data

        return {
            "ok": True,
            "steps": steps,
            "results": results,
            "history": self.agent.history,
        }
