"""Tool composition: pipelines and chains of agent tools.

`Pipeline` runs tools sequentially, feeding the previous output as
input to the next (with optional field mapping). `Chain` runs tools and
collects all results. Both are agent-usable: they return structured
results just like a single tool call.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from agent_software.gateway import Gateway


class PipelineStep:
    def __init__(
        self,
        tool: str,
        args: Optional[Dict[str, Any]] = None,
        input_from: Optional[str] = None,  # previous step result key to use as `args`
        output_key: Optional[str] = None,  # store this step's output under this name
    ):
        self.tool = tool
        self.args = args or {}
        self.input_from = input_from
        self.output_key = output_key


class PipelineResult:
    def __init__(self, ok: bool, steps: List[Dict[str, Any]], error: Optional[str] = None, error_code: Optional[str] = None):
        self.ok = ok
        self.steps = steps
        self.error = error
        self.error_code = error_code

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "steps": self.steps,
            "error": self.error,
            "error_code": self.error_code,
        }

    @property
    def final(self) -> Optional[Dict[str, Any]]:
        return self.steps[-1]["result"] if self.steps and self.steps[-1]["ok"] else None


class Pipeline:
    """Execute a list of tools in sequence; stop on first failure."""

    def __init__(self, gateway: Gateway, steps: List[PipelineStep]):
        self.gateway = gateway
        self.steps = steps

    def run(self, initial_args: Optional[Dict[str, Any]] = None) -> PipelineResult:
        args = dict(initial_args or {})
        context: Dict[str, Any] = {}
        step_results: List[Dict[str, Any]] = []

        for idx, step in enumerate(self.steps):
            # Resolve input: if input_from set, use prior step output as args
            if step.input_from and step.input_from in context:
                run_args = {**step.args, "input": context[step.input_from]}
            else:
                run_args = {**step.args, **args}

            result = self.gateway.call(step.tool, run_args)
            entry = {
                "step": idx,
                "tool": step.tool,
                "args": run_args,
                "ok": result.ok,
                "result": result.data,
                "error": result.error,
                "error_code": result.error_code,
            }
            step_results.append(entry)
            context[step.tool] = result.data if result.ok else None
            if step.output_key and result.ok:
                context[step.output_key] = result.data

            if not result.ok:
                return PipelineResult(
                    ok=False,
                    steps=step_results,
                    error=f"Step {idx} ({step.tool}) failed: {result.error}",
                    error_code=result.error_code,
                )

        return PipelineResult(ok=True, steps=step_results)


class Chain:
    """Execute tools independently and collect every result."""

    def __init__(self, gateway: Gateway, calls: List[Dict[str, Any]]):
        # calls: [{"tool": str, "args": dict, "key": str}]
        self.gateway = gateway
        self.calls = calls

    def run(self) -> Dict[str, Any]:
        outputs: Dict[str, Any] = {}
        overall_ok = True
        for call in self.calls:
            tool = call["tool"]
            args = call.get("args", {})
            key = call.get("key", tool)
            result = self.gateway.call(tool, args)
            outputs[key] = {
                "ok": result.ok,
                "data": result.data,
                "error": result.error,
                "error_code": result.error_code,
            }
            if not result.ok:
                overall_ok = False
        return {"ok": overall_ok, "outputs": outputs}
