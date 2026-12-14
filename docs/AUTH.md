# Authentication guide

## Identities

AgentOS supports two actor types:

1. **Users** — human beings. Authenticate via email + password, receive a session cookie.
2. **Agents** — machine identities. Authenticate via scoped API keys (`X-API-Key`).

## Sessions

- Cookie name: `agentos_session` (configurable via `SESSION_COOKIE_NAME`).
- Default max age: 7 days (`SESSION_COOKIE_MAX_AGE`).
- HttpOnly, SameSite=Lax, Secure (set `SESSION_COOKIE_SECURE=true` in production with HTTPS).

## API keys

- Prefix: `agentos_live_` (configurable).
- Stored as PBKDF2-HMAC-SHA256 hash + salt.
- Scopes are stored as JSON arrays and checked by the policy engine.
- Rotate keys regularly; revoke compromised keys immediately.

## Endpoints

- `POST /api/v1/auth/login` — email/password login.
- `GET /api/v1/auth/me` — current identity.
- `POST /api/v1/auth/logout` — revoke session.

## Identity resolution order

1. Session cookie.
2. `X-API-Key` header.
3. `Authorization: Bearer <token>`.

## Code example (Python)

```python
import requests

# Create a task as an agent
res = requests.post(
    "http://localhost:8765/api/v1/tasks",
    headers={"X-API-Key": "agentos_live_..."},
    json={"capability_id": "echo", "name": "ping", "input_payload": {"message": "hi"}},
)
print(res.json())
```
