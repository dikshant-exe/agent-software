# Software Built for AI Agents

Infrastructure for software that AI agents can actually use.

Most software is built for humans: clicky UIs, inconsistent JSON, undocumented endpoints. This project is the opposite — it's software built *for agents*: machine-readable capability contracts, strict I/O validation, an agent-native API gateway, a registry, agent memory, tool composition, auth, rate limiting, and metrics.

## Ranked idea (from the shortlist)

#9 Software Built for AI Agents — Market 10, Feasibility 8, GitHub potential 10, Career signal 10.

## What's in the box

**Core (`agent_software/`)**
- `models.py` — data models: `Tool`, `Agent`, `Call`, `Result`
- `registry.py` — thread-safe capability catalog
- `schema.py` — JSON Schema (draft-07 subset) input/output validation
- `gateway.py` — agent-native API router with structured error results
- `store.py` — pluggable JSON persistence
- `memory.py` — agent conversation + fact memory (persisted to JSON)
- `composition.py` — `Pipeline` (sequential, stop-on-fail) and `Chain` (parallel collect)
- `agent.py` — base `Agent` class with HTTP calls + structured retries
- `auth.py` — API-key auth + rate-limit WSGI middleware
- `metrics.py` — per-tool call/error/latency metrics, `GET /metrics`
- `cli.py` — stdlib WSGI server: `/tools`, `/call`, `/metrics`, `/health`, `/` frontend; stdio mode

**Agent tools (`examples/`)**
| Tool | What it does |
|------|--------------|
| `get_weather` | Current weather for a city (deterministic stub) |
| `calculate` | Safe arithmetic (+, -, *, /, **, parens) via `ast`, no eval |
| `filesystem` | Sandboxed read/write inside `data/fs` |
| `todo` | In-memory add/list/done/delete task list |
| `fetch` | HTTP GET a URL, return status + text |
| `run_code` | Sandboxed pure Python expression evaluation |
| `transform_data` | Transform JSON/CSV tabular data safely |

**Agents (`examples/`)**
| Agent | What it does |
|-------|--------------|
| `research_agent.py` | Fetch a URL, log a todo to summarize it |
| `orchestrator.py` | Chain calculate → fetch → todo |
| `planner_agent.py` | Plan + run calculate → fetch → todo as a Pipeline |
| `swarm.py` | Run many independent calls via Chain |

**Tests** (`tests/`): registry, schema, gateway, composition, memory, metrics.

**Docs** (`docs/`): `AGENT_CONTRACT.md`, `API.md`, `AGENTS.md`.

## Quick start

```bash
pip install -r requirements.txt
python -m agent_software.cli --registry data/registry.json --frontend frontend
```

Then open `http://127.0.0.1:8765/` — the frontend lists registered tools and lets you call them with JSON args.

With auth + rate limit:

```bash
python -m agent_software.cli --registry data/registry.json --frontend frontend \
  --api-key dev-key --rate-limit 120
```

Stdio mode (pipe calls in, get structured results out):

```bash
echo '{"tool":"calculate","args":{"expression":"2+2"}}' | python -m agent_software.cli --stdio
```

Python API:

```python
from agent_software import Registry, Gateway, Tool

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

## Docker

```bash
docker compose up -d
# open http://localhost:8765/
```

## Run an agent

```bash
# Terminal 1
python -m agent_software.cli --registry data/registry.json --frontend frontend

# Terminal 2
python -c "
from examples.research_agent import ResearchAgent
print(ResearchAgent().research('https://example.com'))
"
```

## Agent contract

See `docs/AGENT_CONTRACT.md`. The short version: every tool declares strict
input/output schemas, the gateway enforces both, and errors are structured
so agents can retry or self-correct.

## Why this is useful

Agents today glue together brittle screen-scrapers and undocumented APIs. This gives them a real interface layer: discoverable capabilities, typed contracts, predictable failures, memory, composition, auth, and metrics. Build agents on top of it, or wrap existing services so agents can consume them without guesswork.

---

No AI slop. Just structured software for agents.
