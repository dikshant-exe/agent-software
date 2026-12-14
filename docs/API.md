# API documentation

AgentOS exposes a versioned REST API at `/api/v1`. All responses are JSON.

## Authentication

- Human users: session cookie (`agentos_session`) set after login.
- Agents / developers: `X-API-Key: agentos_live_...` header.

## Base URL

`http://127.0.0.1:8765/api/v1`

## Endpoints

### Capabilities

| Method | Path | Description |
|--------|------|-------------|
| GET | `/capabilities` | List capabilities for the organization |
| GET | `/capabilities/{id}` | Get a single capability |

### Tasks

| Method | Path | Description |
|--------|------|-------------|
| GET | `/tasks` | List tasks |
| POST | `/tasks` | Create a task |
| GET | `/tasks/{id}` | Get a task |
| POST | `/tasks/{id}/execute` | Execute a task (idempotency via `X-Idempotency-Key`) |

### Executions

| Method | Path | Description |
|--------|------|-------------|
| GET | `/executions` | List executions |
| GET | `/executions/{id}` | Get an execution |

### Receipts (proof-carrying actions)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/receipts/{id}` | Verify an execution receipt (integrity + signature) |

### Approvals

| Method | Path | Description |
|--------|------|-------------|
| GET | `/approvals` | List approvals |
| POST | `/approvals/{id}/decide` | Approve or reject (`{"approved": bool, "comment": str}`) |

### Audit

| Method | Path | Description |
|--------|------|-------------|
| GET | `/audit` | List audit events |

### Auth

| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/login` | Human login (returns session token) |
| GET | `/auth/me` | Current identity |
| POST | `/auth/logout` | Logout |

### Health

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |

## Error shape

```json
{
  "error": "not_found",
  "message": "Task not found",
  "status_code": 404
}
```

Common codes: `invalid_json`, `missing_field`, `unauthorized`, `forbidden`, `not_found`, `execution_error`, `rate_limited`.

## Example

Create a task:

```bash
curl -X POST http://127.0.0.1:8765/api/v1/tasks \
  -H "X-API-Key: agentos_live_xxx" \
  -H "Content-Type: application/json" \
  -d '{"capability_id":"echo","name":"ping","input_payload":{"message":"hi"}}'
```

## SDK

No published SDK yet. The API is REST+JSON and trivial to call from any language. Python and TypeScript SDKs are under consideration (see ROADMAP).
