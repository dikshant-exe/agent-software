# Agent Contract

Every tool built for agents must honor this contract. The gateway enforces
it; agents depend on it.

## 1. Declared schema

A tool exposes two JSON Schema (draft-07) dicts:

- `input_schema` — what the agent must send.
- `output_schema` — what the tool promises to return.

Schemas are strict by default: `additionalProperties: false`, `required`
fields enforced, types checked. Agents that violate the contract get a
structured `ValidationError` before any handler runs.

## 2. Handler shape

A handler is a pure function:

```python
def handler(args: dict) -> dict:
    ...
```

It receives validated input and must return a dict matching
`output_schema`. Raising an exception produces a structured
`handler_error` result — never an uncaught traceback leaking to the agent.

## 3. Result shape

Every gateway call returns:

```json
{
  "ok": true|false,
  "data": {...} | null,
  "error": "string | null",
  "error_code": "tool_not_found | invalid_input | handler_not_found | invalid_output | handler_error | parse_error | null",
  "tool": "tool_name | null",
  "ts": "ISO-8601 timestamp"
}
```

Agents branch on `ok` and retry or self-correct using `error_code`.

## 4. Discovery

`GET /tools` lists registered tool names. Agents introspect before
calling — no undocumented endpoints.

## 5. Idempotency

`Call.idempotency_key` is reserved for safe retries. Handlers may use it
to deduplicate; the gateway stores it but does not enforce semantics.

---

If your tool doesn't declare schemas, validate I/O, and return structured
results, it's not built for agents — it's built for humans, and agents
will break it.
