"""Command-line entry point for the agent gateway.

Serves:
- GET /tools  - list registered tools
- POST /call  - invoke a tool with validated args
- GET /       - frontend single-page app

Registers every example tool under examples/ so the gateway is useful
out of the box: weather, calculator, filesystem, todo, fetch.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional

from agent_software import Gateway
from agent_software.models import Tool
from agent_software.registry import Registry
from agent_software.store import JsonStore, tool_from_dict, tool_to_dict

# Example tools shipped with the project.
try:  # pragma: no cover - optional at import time
    from examples import calculator, filesystem, todo, web_fetch, weather_agent  # noqa: F401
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


def build_gateway(registry: Registry) -> Gateway:
    gateway = Gateway(registry)

    # Register every example tool + its handler.
    for name, tool in EXAMPLE_TOOLS.items():
        registry.register(tool)
        handler = EXAMPLE_HANDLERS.get(name)
        if handler is not None:
            gateway.register_handler(name, handler)

    # Persist registry after registration.
    return gateway


def make_app(gateway: Gateway, frontend_dir: Optional[Path]):
    """WSGI app: /tools, /call API plus static frontend at /."""

    frontend_index = frontend_dir / "index.html" if frontend_dir else None

    def app(environ, start_response):
        path = environ["PATH_INFO"]
        method = environ["REQUEST_METHOD"]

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
            result = gateway.call(call.get("tool", ""), call.get("args", {}), call.get("agent_id"))
            body = json.dumps(result.to_dict()).encode()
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
            # serve static assets under frontend/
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
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (stdio mode when --stdio)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    parser.add_argument("--stdio", action="store_true", help="Read calls from stdin, write results to stdout")
    parser.add_argument("--frontend", default="frontend", help="Directory of static frontend to serve")
    args = parser.parse_args(argv)

    registry = Registry()
    store = JsonStore(args.registry)
    for data in store.load():
        registry.register(tool_from_dict(data))

    gateway = build_gateway(registry)

    # Persist on registration by wrapping register.
    base_register = registry.register

    def persist_register(tool: Tool) -> None:
        base_register(tool)
        store.save([tool_to_dict(t) for t in registry.list()])

    registry.register = persist_register  # type: ignore[method-assign]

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

    frontend_dir = Path(args.frontend) if args.frontend else None
    app = make_app(gateway, frontend_dir)

    try:
        from wsgiref.simple_server import make_server  # stdlib

        httpd = make_server(args.host, args.port, app)
        where = args.host or "127.0.0.1"
        print(f"Agent gateway listening on http://{where}:{args.port}")
        if frontend_dir and (frontend_dir / "index.html").is_file():
            print(f"Frontend: http://{where}:{args.port}/")
        httpd.serve_forever()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
