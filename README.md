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
python -m agent_software.gateway --registry data/registry.json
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

## Agent contract

See `docs/AGENT_CONTRACT.md`. The short version: every tool declares a strict input/output schema, the gateway enforces it, and errors are structured so an agent can retry or self-correct.

## Why this is useful

Agents today glue together brittle screen-scrapers and undocumented APIs. This gives them a real interface layer: discoverable capabilities, typed contracts, and predictable failures. Build agents on top of it, or wrap existing services so agents can consume them without guesswork.

---

No AI slop. Just structured software for agents.