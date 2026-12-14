# Threat model

## Assets protected

1. Agent credentials (API keys).
2. Execution inputs/outputs and receipts.
3. Audit log integrity.
4. Cross-tenant data separation.
5. Approval workflow integrity.

## Threats and mitigations

| Threat | Mitigation |
|--------|------------|
| Broken authentication | PBKDF2-hashed passwords, scoped API keys, session expiry |
| Broken object-level authorization | `organization_id` scoping on all queries; policy engine on every request |
| Privilege escalation | Deny-override RBAC+ABAC; least-privilege defaults |
| Cross-tenant data exposure | Tenant isolation column + filtered queries |
| Injection | JSON Schema validation; no raw SQL string interpolation |
| SSRF | `fetch` capability is not exposed without external runner config |
| Unsafe deserialization | JSON only; no pickle/eval |
| Secret leakage | Secrets hashed; never logged or returned |
| Replay attacks | Idempotency keys on tasks and executions |
| CSRF | SameSite cookies; header-based API auth |
| Rate-limit abuse | Per-IP token bucket |
| Prompt injection via external content | External tool outputs treated as untrusted; validated against schema |
| Malicious tool outputs | Capability output validated against declared schema |
| Unauthorized tool execution | Permission check before every capability invocation |
| Agent impersonation | API key authentication; key rotation/revocation |
| Excessive agent permissions | Minimal default grants; regular permission review |
| Insecure webhook handling | Secret-signed webhooks; delivery retry with backoff |

## Assumptions

- The SQLite database file is protected by filesystem permissions.
- TLS terminates at a reverse proxy in production.
- Application secrets (`APP_SECRET`) are set via environment variables, never committed.

## Out of scope

- End-user device compromise.
- Compromise of the hosting provider.
- Cryptographic attacks on SHA-256 / PBKDF2 beyond standard assumptions.
