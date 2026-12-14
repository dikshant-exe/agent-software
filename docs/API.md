# Gateway API

Base URL: `http://127.0.0.1:8765`

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check. Returns `{"ok": true, "tools": N}`. |
| GET | `/tools` | List registered tool names. |
| POST | `/call` | Invoke a tool. Body: `{"tool": str, "args": dict, "agent_id?": str}`. |
| GET | `/metrics` | Prometheus-style text metrics. |

## POST /call request

```json
{
  "tool": "get_weather",
  "args": {"city": "Berlin"},
  "agent_id": "agent-1"
}
```

`agent_id` is optional and recorded in history/memory.

## POST /call response

```json
{
  "ok": true,
  "data": {"city": "Berlin", "temp_c": 18.2},
  "error": null,
  "error_code": null,
  "tool": "get_weather",
  "ts": "2026-12-14T00:00:00+00:00"
}
```

On failure `ok` is false and `error_code` is one of:
`tool_not_found`, `invalid_input`, `handler_not_found`,
`invalid_output`, `handler_error`, `parse_error`.

## Auth (optional)

Start with `--api-key key1,key2`. Send `X-API-Key: <key>` on every
request. `/tools` and `/health` are exempt.

## Rate limit (optional)

Start with `--rate-limit 120` (requests per minute per IP). Exceeding
returns `429` with `error_code: rate_limited`.

## Frontend

`GET /` serves a single-page app to browse tools and call them interactively.
