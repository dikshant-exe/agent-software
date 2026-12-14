"""Command-line entry point for the agent gateway."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Dict

from .gateway import Gateway
from .models import Tool
from .registry import Registry
from .store import JsonStore, tool_from_dict, tool_to_dict


def build_tool(name: str, input_schema: Dict, output_schema: Dict) -> Tool:
    return Tool(
        name=name,
        description=f"Agent tool: {name}",
        input_schema=input_schema,
        output_schema=output_schema,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent-native API gateway")
    parser.add_argument("--registry", default="data/registry.json", help="Path to registry JSON file")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (stdin mode when --stdio)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    parser.add_argument("--stdio", action="store_true", help="Read calls from stdin, write results to stdout")
    args = parser.parse_args(argv)

    registry = Registry()
    store = JsonStore(args.registry)
    for data in store.load():
        registry.register(tool_from_dict(data))

    gateway = Gateway(registry)

    # Persist on registration by wrapping register
    base_register = registry.register

    def persist_register(tool: Tool) -> None:
        base_register(tool)
        store.save([tool_to_dict(t) for t in registry.list()])

    registry.register = persist_register  # type: ignore[method-assign]

    if args.stdio:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                call = json.loads(line)
                result = gateway.call(call["tool"], call.get("args", {}), call.get("agent_id"))
            except Exception as exc:  # pragma: no cover
                result = __import__("agent_software.models", fromlist=["Result"]).Result(
                    ok=False, error=str(exc), error_code="parse_error"
                )
            sys.stdout.write(json.dumps(result.to_dict()) + "\n")
            sys.stdout.flush()
        return 0

    try:
        from wsgiref.simple_server import make_server  # stdlib

        def app(environ, start_response):
            if environ["PATH_INFO"] == "/tools" and environ["REQUEST_METHOD"] == "GET":
                body = json.dumps({"tools": gateway.list_tools()}).encode()
                start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
                return [body]
            if environ["PATH_INFO"] == "/call" and environ["REQUEST_METHOD"] == "POST":
                length = int(environ.get("CONTENT_LENGTH", 0) or 0)
                raw = environ["wsgi.input"].read(length)
                try:
                    call = json.loads(raw.decode("utf-8")) if raw else {}
                except Exception:
                    call = {}
                result = gateway.call(call.get("tool", ""), call.get("args", {}), call.get("agent_id"))
                body = json.dumps(result.to_dict()).encode()
                start_response("200 OK", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))])
                return [body]
            body = b"not found"
            start_response("404 Not Found", [("Content-Length", str(len(body)))])
            return [body]

        httpd = make_server(args.host, args.port, app)
        print(f"Agent gateway listening on http://{args.host}:{args.port}")
        httpd.serve_forever()
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
