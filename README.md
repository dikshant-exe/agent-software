# AgentOS

**Execution infrastructure for AI agents.**

AgentOS is the platform layer for software built for AI agents. It gives agents verifiable execution receipts, scoped permissions, human approval workflows, capability discovery, and full observability — so agents operate under authority you control, with evidence you can audit.

---

## The problem

As AI agents become primary software users, teams need infrastructure that treats agents as first-class, untrusted actors. Today, agents glue together brittle screen-scrapers and undocumented APIs. There is no standard for:

- **Who authorized an agent to act.**
- **What the agent was permitted to do.**
- **What actually happened, with verifiable evidence.**
- **Whether a human approved the operation.**

AgentOS answers: *who did what, under which authority, with what result, and what evidence proves it?*

---

## Signature feature: Proof-carrying actions

Every meaningful agent operation in AgentOS produces an **execution receipt** — a verifiable, tamper-evident record containing:

| Field | Meaning |
|-------|---------|
| Agent | Which agent initiated the action |
| Operation | What was requested |
| Authority | Which permissions were evaluated |
| Approval | Whether human approval was required and granted |
| Result | What actually happened |
| Timestamp | When it happened |
| Success/Failure | Whether it succeeded or failed |
| Resources | What resources were affected |
| Reversible | Whether the operation can be reversed |
| Evidence | Which audit records support the result |

Receipts are cryptographically signed and stored immutably **at the database
layer** (SQLite triggers reject UPDATE/DELETE on `audit_events` and
`execution_receipts`). They are not a superficial activity log — they are a
fundamental architectural capability.

---

## Core capabilities

- **Agent identity & authentication** — human users and machine agents, scoped API keys, session management, credential rotation, revocation.
- **Capability registry** — machine-readable discovery of tools with input/output schemas, required permissions, versions, and error definitions.
- **Execution engine** — structured task execution with lifecycle states, timeouts, retries, idempotency, cancellation, and concurrency controls.
- **Permissions** — RBAC + ABAC policy engine; least-privilege, resource-level and operation-level enforcement.
- **Human approval** — sensitive operations route to approvers before execution; approval history is auditable.
- **Workflow orchestration** — multi-step workflows with dependencies, conditional execution, failure isolation, and compensation.
- **Audit & observability** — append-only audit log, execution traces, metrics, correlation IDs, exportable evidence.
- **Developer platform** — versioned REST API, OpenAPI-ready endpoints, developer dashboard, SDK-ready design, webhooks.
- **Resource & usage management** — usage tracking, quotas, rate limits, workspace limits.

---

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│   Agents    │────▶│   Gateway    │────▶│  Policy Engine  │
│   (API keys)│     │  (auth + TLS)│     │  (RBAC + ABAC)  │
└─────────────┘     └──────────────┘     └─────────────────┘
                                              │
                                              ▼
                                      ┌───────────────┐
                                      │  Execution    │
                                      │   Engine      │
                                      │  + Receipts   │
                                      └───────────────┘
                                              │
                                              ▼
                                      ┌───────────────┐
                                      │  SQLite (WAL) │
                                      │  + Audit Log  │
                                      └───────────────┘
```

---

## Quick start

### 1. Clone and install

```bash
git clone https://github.com/dikshant-exe/agent-software.git
cd agent-software
python -m pip install -r requirements.txt
```

### 2. Initialize and seed the database

```bash
python -m agentos init
python -m agentos seed
```

The `seed` command creates a demo organization, a demo user, a demo agent, and sample capabilities (echo, calculate). It prints a demo Agent API key — save it, it's shown only once.

### 3. Run the server

```bash
python -m agentos run
```

Open **http://127.0.0.1:8765/** for the platform, or **http://127.0.0.1:8765/api/docs** for the API reference.

### 4. Call the API as an agent

```bash
curl -X POST http://127.0.0.1:8765/api/v1/tasks \
  -H "X-API-Key: agentos_live_<your-key>" \
  -H "Content-Type: application/json" \
  -d '{
    "capability_id": "echo",
    "name": "Send status",
    "input_payload": { "message": "hello" }
  }'
```

Then verify the execution receipt:

```bash
curl http://127.0.0.1:8765/api/v1/receipts/<receipt-id>
```

---

## Docker

```bash
docker compose up -d
```

The platform is available at **http://localhost:8765**. Persistent data lives in `./data`.

---

## API overview

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/capabilities` | List capabilities |
| `GET` | `/api/v1/capabilities/{id}` | Get a capability |
| `POST` | `/api/v1/tasks` | Create a task |
| `GET` | `/api/v1/tasks/{id}` | Get a task |
| `POST` | `/api/v1/tasks/{id}/execute` | Execute a task |
| `GET` | `/api/v1/executions` | List executions |
| `GET` | `/api/v1/executions/{id}` | Get an execution |
| `GET` | `/api/v1/receipts/{id}` | Verify a receipt |
| `GET` | `/api/v1/approvals` | List approvals |
| `POST` | `/api/v1/approvals/{id}/decide` | Approve / reject |
| `GET` | `/api/v1/audit` | Audit events |
| `GET` | `/api/v1/health` | Health check |

Authenticate with `X-API-Key` header or session cookie.

---

## Security

AgentOS treats every agent as untrusted. Authorization is enforced server-side on every request. API keys are hashed with PBKDF2-HMAC-SHA256. Security headers (CSP, X-Frame-Options, etc.) are enforced. All security-relevant events are recorded in an immutable audit log.

See [`docs/SECURITY.md`](docs/SECURITY.md) and [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md).

**This software is not certified or independently audited.** Do not deploy to production handling sensitive data without a professional security review.

---

## Legal drafts

Draft legal documents are in [`legal/`](legal/):

- `TERMS_OF_SERVICE.md`
- `PRIVACY_POLICY.md`
- `COOKIE_POLICY.md`
- `ACCEPTABLE_USE_POLICY.md`
- `SECURITY_POLICY.md`
- `RESPONSIBLE_DISCLOSURE.md`
- `DATA_PROCESSING_AGREEMENT.md`
- `SUBPROCESSORS.md`

These are drafts, not legal opinions. Placeholders in brackets require real business information and review by qualified legal counsel.

---

## Project status

| Area | Status |
|------|--------|
| Core execution engine | Implemented |
| Execution receipts (signed + verifiable) | Implemented |
| Immutable audit log (DB-enforced triggers) | Implemented |
| Capability registry | Implemented |
| Permissions (RBAC + ABAC, fail-closed) | Implemented |
| Human approvals | Implemented |
| Workflow orchestration | Implemented (no compensation/rollback) |
| REST API (v1) | Implemented |
| Python SDK | Implemented |
| TypeScript SDK | Implemented |
| Frontend dashboard | Implemented |
| MCP server adapter | Implemented (feature flag, stdio) |
| Webhooks (signed delivery) | Implemented |
| Execution retry | Implemented (basic) |
| Execution replay | Implemented |
| Backup / restore | Implemented (CLI) |
| Docker / Compose | Implemented |
| CI / automated tests | Implemented (GitHub Actions) |
| Legal pages (drafts) | Implemented |
| SEO (sitemap, robots, meta) | Implemented |
| Billing | Not implemented (feature flag) |
| Email | Not implemented (feature flag) |
| Hard execution timeouts | Not enforced (stored, best-effort only) |
| Concurrency limiting | Configured, not enforced |
| Distributed rate limiting | Not implemented (single-process in-memory) |

---

### Known limitations
- **Execution timeouts**: `timeout_seconds` is stored on tasks/executions but is not enforced at the OS level. Long-running capabilities run to completion unless they return.
- **Concurrency**: `MAX_CONCURRENT_EXECUTIONS` is configured but not enforced; executions run sequentially within a single server process.
- **Distributed rate limiting**: rate limiting is per-process in-memory. For multiple nodes, replace with a shared store (e.g., Redis).
- **Compensation**: workflow failure isolation continues other steps, but earlier step effects are not automatically rolled back. Add compensation logic in capability handlers where needed.
- **Production readiness**: this is not certified or independently audited. Do not deploy to production handling sensitive data without a professional security review.


---

## Contributing

See [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md) and [`docs/CODE_OF_CONDUCT.md`](docs/CODE_OF_CONDUCT.md).

---

## License

MIT License. See [`LICENSE`](LICENSE).

---

> **Honest note:** AgentOS is infrastructure software for an emerging domain. It is designed to be correct, auditable, and operable — not to be a flashy AI demo. If you're building agent-native systems, we'd consider it a success if this platform helps you sleep better at night.
