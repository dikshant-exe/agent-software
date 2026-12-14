"""Command-line entry point for the agent gateway.

Serves:
- GET /tools     - list registered tools
- POST /call     - invoke a tool with validated args
- GET /metrics   - Prometheus-style metrics
- GET /health    - health check
- GET /          - frontend single-page app

Registers every example tool under examples/ out of the box.
Supports --api-key (auth) and --rate-limit (requests per minute per IP).

Run:
    python -m agent_software.cli --registry data/registry.json --frontend frontend --api-key dev-key --rate-limit 120
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, Optional

from agent_software import Gateway, Result  # noqa: F401  (kept for compat)
from agent_software.agent import Agent as BaseAgent
from agent_software.auth import AuthMiddleware, RateLimitMiddleware
from agent_software.composition import Chain, Pipeline, PipelineResult, PipelineStep
from agent_software.gateway import Gateway
from agent_software.metrics import Metrics, MetricsMiddleware
from agent_software.models import Tool
from agent_software.memory import Memory
from agent_software.registry import Registry
from agent_software.store import JsonStore, tool_from_dict, tool_to_dict

# Example tools shipped with the project.
try:
    from examples import (  # noqa: F401
        calculator,
        filesystem,
        todo,
        web_fetch,
        weather_agent,
    )
except Exception:  # pragma: no cover
    calculator = filesystem = todo = web_fetch = weather_agent = None  # type: ignore

EXAMPLE_TOOLS: Dict[str, Tool] = {}
if weather_agent:
    EXAMPLE_TOOLS[weather_agent.TOOL.name] = weather_agent.TOOL
if calculator:
    EXAMPLE_TOOLS[calculator.TOOL.name] = calculator.TOOL
if filesystem:
    EXAMPLE_TOOLS[filesystem.TOOL.name] = filesystem.TOOL
if todo:
    EXAMPLE_TOOLS[todo.TOOL.name] = todo.TOOL
if web_fetch:
    EXAMPLE_TOOLS[web_fetch.TOOL.name] = web_fetch.TOOL

EXAMPLE_HANDLERS: Dict[str, object] = {}
if weather_agent:
    EXAMPLE_HANDLERS["get_weather"] = weather_agent.handler
if calculator:
    EXAMPLE_HANDLERS["calculate"] = calculator.handler
if todo:
    EXAMPLE_HANDLERS["todo"] = todo.handler
if web_fetch:
    EXAMPLE_HANDLERS["fetch"] = web_fetch.handler
if filesystem:
    EXAMPLE_HANDLERS["filesystem"] = filesystem.make_handler("data/fs")


def build_gateway(registry: Registry, memory: Optional[Memory] = None) -> Gateway:
    gateway = Gateway(registry)

    for name, tool in EXAMPLE_TOOLS.items():
        registry.register(tool)
        handler = EXAMPLE_HANDLERS.get(name)
        if handler is not None:
            gateway.register_handler(name, handler)

    # Wrap call to record into memory if provided.
    base_call = gateway.call

    def call_with_memory(tool_name: str, args: Dict, agent_id: Optional[str] = None) -> Result:
        start = time.time()
        result = base_call(tool_name, args, agent_id)
        seconds = time.time() - start
        if memory:
            memory.add(
                "tool_call",
                {"tool": tool_name, "args": args, "ok": result.ok, "error": result.error, "latency_ms": round(seconds * 1000, 2)},
            )
        return result

    gateway.call = call_with_memory  # type: ignore[method-assign]
    return gateway


def make_app(gateway: Gateway, metrics: Metrics, frontend_dir: Optional[Path]):
    """WSGI app with /tools, /call, /metrics, /health, plus static frontend."""

    frontend_index = frontend_dir / "index.html" if frontend_dir else None

    def app(environ, start_response):
        path = environ.get("PATH_INFO", "")
        method = environ.get("REQUEST_METHOD", "")

        # --- API ---
        if path == "/tools" and method == "GET":
            body = json.dumps({"tools": gateway.list_tools()}).encode()
            start_response(
                "200 OK",
                [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
            )
            return [body]

        if path == "/call" and method == "POST":
            length = int(environ.get("CONTENT_LENGTH", 0) or 0)
            raw = environ["wsgi.input"].read(length)
            try:
                call = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                call = {}
            start = time.time()
            result = gateway.call(call.get("tool", ""), call.get("args", {}), call.get("agent_id"))
            seconds = time.time() - start
            metrics.record(call.get("tool", "unknown"), result.ok, seconds)
            body = json.dumps(result.to_dict()).encode()
            start_response(
                "200 OK",
                [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
            )
            return [body]

        if path == "/health" and method == "GET":
            body = json.dumps({"ok": True, "tools": len(gateway.list_tools())}).encode()
            start_response(
                "200 OK",
                [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
            )
            return [body]

        # --- Frontend ---
        if frontend_index is not None:
            if path in ("/", ""):
                data = frontend_index.read_bytes()
                start_response("200 OK", [("Content-Type", "text/html"), ("Content-Length", str(len(data)))])
                return [data]
            rel = path.lstrip("/")
            candidate = frontend_dir / rel if frontend_dir else None
            if candidate and candidate.is_file():
                data = candidate.read_bytes()
                ctype = "text/css" if rel.endswith(".css") else "application/javascript"
                start_response("200 OK", [("Content-Type", ctype), ("Content-Length", str(len(data)))])
                return [data]

        body = b"not found"
        start_response("404 Not Found", [("Content-Length", str(len(body)))])
        return [body]

    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent-native API gateway")
    parser.add_argument("--registry", default="data/registry.json", help="Path to registry JSON file")
    parser.add_argument("--memory", default="data/memory.json", help="Path to agent memory JSON file")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (stdio mode when --stdio)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    parser.add_argument("--stdio", action="store_true", help="Read calls from stdin, write results to stdout")
    parser.add_argument("--frontend", default="frontend", help="Directory of static frontend to serve")
    parser.add_argument("--api-key", default=None, help="Require X-API-Key header (comma-separated for multiple)")
    parser.add_argument("--rate-limit", type=int, default=None, help="Max requests per minute per IP")
    args = parser.parse_args(argv)

    registry = Registry()
    store = JsonStore(args.registry)
    for data in store.load():
        registry.register(tool_from_dict(data))

    memory = Memory(args.memory)
    metrics = Metrics()
    gateway = build_gateway(registry, memory)

    # Persist on registration.
    base_register = registry.register

    def persist_register(tool: Tool) -> None:
        base_register(tool)
        store.save([tool_to_dict(t) for t in registry.list()])

    registry.register = persist_register  # type: ignore[method-assign]

    app = make_app(gateway, metrics, Path(args.frontend) if args.frontend else None)

    # Wrap middleware (order: rate-limit outer, auth inner)
    if args.rate_limit:
        app = RateLimitMiddleware(app, rate=args.rate_limit)
    if args.api_key:
        keys = [k.strip() for k in args.api_key.split(",") if k.strip()]
        app = AuthMiddleware(app, keys=keys)
    app = MetricsMiddleware(app, metrics)

    if args.stdio:
        ResultClass = __import__("agent_software.models", fromlist=["Result"]).Result
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                call = json.loads(line)
                result = gateway.call(call["tool"], call.get("args", {}), call.get("agent_id"))
            except Exception as exc:  # pragma: no cover
                result = ResultClass(ok=False, error=str(exc), error_code="parse_error")
            sys.stdout.write(json.dumps(result.to_dict()) + "\n")
            sys.stdout.flush()
        return 0

    try:
        from wsgiref.simple_server import make_server  # stdlib

        httpd = make_server(args.host, args.port, app)
        where = args.host or "127.0.0.1"
        print(f"Agent gateway listening on http://{where}:{args.port}")
        if args.api_key:
            print("Auth: enabled (X-API-Key required)")
        if args.rate_limit:
            print(f"Rate limit: {args.rate_limit} req/min per IP")
        if Path(args.frontend).joinpath("index.html").is_file():
            print(f"Frontend: http://{where}:{args.port}/")
        print(f"Metrics: http://{where}:{args.port}/metrics")
        httpd.serve_forever()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
