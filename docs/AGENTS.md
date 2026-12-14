# Agents

Agents are small programs that call the gateway over HTTP using the
structured `Result` contract. They can plan, chain, retry, and remember.

## Base Agent

`agent_software.agent.Agent` — POSTs to `/call`, parses results, retries
on `invalid_input` so agents can self-correct.

```python
from agent_software.agent import Agent

a = Agent("researcher", "http://127.0.0.1:8765")
result = a.run_tool("fetch", {"url": "https://example.com", "timeout": 15})
if result.ok:
    print(result.data)
else:
    print(result.error_code, result.error)  # structured retry signal
```

## Included agents (`examples/`)

| Agent | Behavior |
|-------|----------|
| `research_agent.py` | Fetches a URL, logs a todo to summarize it |
| `orchestrator.py` | Chains calculate → fetch → todo in one workflow |
| `planner_agent.py` | Plans calculate → fetch → todo, runs as a Pipeline |
| `swarm.py` | Runs many independent tool calls via Chain |

## Running an agent

```bash
# Terminal 1
python -m agent_software.cli --registry data/registry.json --frontend frontend

# Terminal 2
python -c "
from examples.research_agent import ResearchAgent
print(ResearchAgent().research('https://example.com'))
"
```

## Writing your own agent

1. Start the gateway.
2. Subclass or use `Agent(base_url)`.
3. Call `agent.run_tool("<tool_name>", {"arg": value})`.
4. Branch on `result.ok` / `result.error_code`; retry with corrected args.

## Composition primitives

`agent_software.composition.Pipeline` — run tools sequentially, stop on
first failure, feed prior outputs forward.

`agent_software.composition.Chain` — run tools independently, collect all
results.

Both return the same structured shape as a single tool call, so agents
can treat a pipeline like one tool.
