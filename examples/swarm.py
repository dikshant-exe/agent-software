"""Swarm: multiple agents running independent tasks concurrently via chains."""

from __future__ import annotations

from typing import Any, Dict, List

from agent_software.agent import Agent
from agent_software.composition import Chain


class AgentSwarm:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.base_url = base_url

    def run(self, tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Run many independent tool calls across the swarm.

        tasks: [{"agent": str, "tool": str, "args": dict, "key": str}]
        Returns aggregated results.
        """
        calls = []
        for idx, task in enumerate(tasks):
            calls.append(
                {
                    "tool": task["tool"],
                    "args": task.get("args", {}),
                    "key": task.get("key", f"task_{idx}"),
                }
            )

        chain = Chain(Agent("swarm-coordinator", self.base_url), calls)
        result = chain.run()

        return {
            "ok": result["ok"],
            "tasks": len(tasks),
            "outputs": result["outputs"],
        }
