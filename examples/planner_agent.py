"""Planner agent: breaks a goal into steps and executes via pipeline.

Demonstrates an agent that plans a workflow then runs it through the
Pipeline composition primitive.
"""

from __future__ import annotations

from typing import Any, Dict, List

from agent_software.agent import Agent
from agent_software.composition import Pipeline, PipelineStep


class PlannerAgent:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.agent = Agent("planner-agent", base_url)

    def plan_and_run(self, expression: str, url: str, note: str) -> Dict[str, Any]:
        """Plan: calculate -> fetch -> todo. Execute as a pipeline."""
        steps: List[PipelineStep] = [
            PipelineStep(tool="calculate", args={"expression": expression}, output_key="calc"),
            PipelineStep(tool="fetch", args={"url": url, "timeout": 15}, output_key="fetched"),
            PipelineStep(tool="todo", args={"op": "add", "title": note}, output_key="todo"),
        ]

        pipeline = Pipeline(self.agent, steps)
        result = pipeline.run()

        if not result.ok:
            return {
                "ok": False,
                "error": result.error,
                "error_code": result.error_code,
                "steps": result.steps,
            }

        return {
            "ok": True,
            "plan": ["calculate", "fetch", "todo"],
            "steps": result.steps,
            "final": result.final,
            "history": self.agent.history,
        }
