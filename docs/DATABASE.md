# Database schema

AgentOS uses SQLite with WAL mode. All tables are scoped by `organization_id` for tenant isolation.

## Core tables

| Table | Purpose |
|-------|---------|
| `organizations` | Tenants (workspaces container) |
| `workspaces` | Workspaces within an organization |
| `users` | Human identities |
| `agents` | Machine agent identities |
| `agent_credentials` | Agent API keys (hashed) |
| `capabilities` | Discoverable agent tools |
| `permissions` | Granular access rules |
| `policies` | Permission assignments to subjects |
| `tasks` | Agent-initiated units of work |
| `executions` | Individual task runs |
| `execution_receipts` | Verifiable proof-carrying receipts |
| `approvals` | Human-in-the-loop approvals |
| `audit_events` | Immutable append-only log |
| `api_keys` | Human developer API keys |
| `webhooks` | Outbound webhook subscriptions |
| `webhook_deliveries` | Webhook delivery attempts |
| `usage_records` | Usage tracking |
| `rate_limit_buckets` | Rate limit diagnostics |
| `sessions` | Human user sessions |

## Key indexes

`idx_orgs_slug`, `idx_tasks_org`, `idx_executions_org`, `idx_executions_agent`, `idx_executions_correlation`, `idx_receipts_hash`, `idx_approvals_task`, `idx_audit_org`, `idx_audit_created`, `idx_usage_org`.

## Tenant isolation

Every table that holds user/agent data has an `organization_id` column. All queries filter by `organization_id`. There is no cross-organization data path in the codebase.

## Migrations

Schema is applied idempotently via `agentos init` / `agentos migrate`. Future migrations add versioned `ALTER TABLE` statements guarded by `IF NOT EXISTS` checks.
