# Architecture

## Overview

AgentOS is a layered WSGI application for AI-agent execution infrastructure. It is deliberately simple: a single Python process, SQLite database, and a server-rendered frontend with a versioned REST API.

## Layers

### 1. Transport layer
WSGI server (stdlib `wsgiref` in dev, Gunicorn/uWSGI in production). Security middleware applies CSP, rate limiting, and security headers to every response.

### 2. API layer (`agentos/api.py`)
Versioned REST API at `/api/v1`. Consistent JSON error shape: `{"error": "<code>", "message": "<text>", "status_code": N}`. Authenticated via `X-API-Key` header or session cookie.

### 3. Web layer (`agentos/web.py`)
Server-rendered HTML pages for the dashboard and settings. Templates use simple placeholder replacement. All page data comes from real API/backend calls — no mock data.

### 4. Domain layer
- `auth.py` — identity resolution (users, agents, API keys, sessions).
- `permissions.py` — RBAC + ABAC policy engine.
- `capabilities.py` — capability registry with schemas.
- `execution.py` — execution engine + proof-carrying receipts.
- `workflows.py` — multi-step workflow orchestration.
- `audit.py` — immutable append-only audit log.

### 5. Data layer (`agentos/db.py`)
SQLite with WAL mode, foreign keys, thread-local connections, and transaction context manager. Schema is idempotent (`CREATE TABLE IF NOT EXISTS`).

## Data flow

1. Caller authenticates (API key or session).
2. Policy engine evaluates RBAC/ABAC against the requested action.
3. If approved, execution engine creates a task + execution.
4. Capability runner executes; output/error is recorded.
5. Execution receipt is generated and cryptographically signed.
6. Audit event is appended.

## Deployment

- **Development:** `python -m agentos run`
- **Production:** `docker compose up -d` or Gunicorn behind a reverse proxy (nginx/Cloudflare) with TLS.
- **Database:** SQLite file at `data/agentos.db` (configurable via `DB_PATH`).

## Scalability notes

Stateless application instances can run behind a load balancer with a shared database. For PostgreSQL migration, the SQL interface is compatible; SQLite is chosen for low operational cost at low-to-medium traffic.
