# Software Built for AI Agents

Infrastructure for software that AI agents can actually use.

Most software is built for humans: clicky UIs, inconsistent JSON, undocumented endpoints. This project is the opposite — it's software built *for agents*: machine-readable capability contracts, strict I/O validation, an agent-native API gateway, and a registry that lets agents discover and invoke tools reliably.

## Ranked idea (from the shortlist)

#9 Software Built for AI Agents — Market 10, Feasibility 8, GitHub potential 10, Career signal 10.

## What's in the box

- `agent_software/registry.py` — capability registry; agents register tools, other agents discover them.
- `agent_software/schema.py` — JSON Schema validation for agent tool input/output. Rejects malformed agent calls early.
- `agent_software/gateway.py` — agent-native API router. Validates, dispatches, and returns structured results/errors.
- `agent_software/store.py` — file-backed persistence for the registry.
- `agent_software/models.py` — data models: `Tool`, `Agent`, `Call`, `Result`.
- `examples/weather_agent.py` — a working example agent tool.
- `tests/` — tests proving validation and dispatch behave.
- `docs/AGENT_CONTRACT.md` — the contract every agent-built tool must honor.

## Quick start

```bash
pip install -r requirements.txt
python -m agent_software.cli --registry data/registry.json --frontend frontend
```

Then open `http://127.0.0.1:8765/` — the frontend lists registered tools and lets you call them with JSON args.

Or stdio mode (pipe calls in, get results out):

```bash
python -m agent_software.cli --stdio
```

```python
from agent_software import Registry, Gateway
from agent_software.models import Tool

reg = Registry()
reg.register(Tool(
    name="get_weather",
    description="Current weather for a city.",
    input_schema={"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    output_schema={"type": "object", "properties": {"city": {"type": "string"}, "temp_c": {"type": "number"}}, "required": ["city", "temp_c"]},
))

gw = Gateway(reg)
result = gw.call("get_weather", {"city": "Berlin"})
print(result)  # -> {"city": "Berlin", "temp_c": 18.2}
```

## Tools included (`examples/`)

| Tool | What it does |
|------|--------------|
| `get_weather` | Current weather for a city (deterministic stub) |
| `calculate` | Safe arithmetic (+, -, *, /, **, parens) via `ast`, no eval |
| `filesystem` | Read/write text files inside `data/fs` (path-escaped sandbox) |
| `todo` | In-memory add/list/done/delete task list |
| `fetch` | HTTP GET a URL, return status + text |

Each one registers a strict `input_schema`/`output_schema` and a handler. Add more by following `examples/weather_agent.py`.

## Agent contract

See `docs/AGENT_CONTRACT.md`. The short version: every tool declares a strict input/output schema, the gateway enforces it, and errors are structured so an agent can retry or self-correct.

## Why this is useful

Agents today glue together brittle screen-scrapers and undocumented APIs. This gives them a real interface layer: discoverable capabilities, typed contracts, and predictable failures. Build agents on top of it, or wrap existing services so agents can consume them without guesswork.

---

No AI slop. Just structured software for agents.