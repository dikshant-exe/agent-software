# Security documentation

## Threat model summary

AgentOS assumes every actor — including AI agents — is potentially untrusted. The platform is designed so that compromise of one component does not lead to full compromise.

## Security controls

| Control | Implementation |
|---------|---------------|
| Authentication | Password + session (users), scoped API keys (agents) |
| Authorization | Server-side RBAC + ABAC on every request |
| Secrets | PBKDF2-HMAC-SHA256 + salt; plaintext never stored/logged |
| Transport security | CSP, HSTS (prod), X-Frame-Options, Referrer-Policy |
| Rate limiting | Per-IP token bucket (configurable) |
| Tenant isolation | `organization_id` on all data tables; queries filtered |
| Audit | Immutable append-only audit log for all security events |
| Input validation | JSON Schema validation on capability inputs |
| CSRF | SameSite cookies; API key header auth |

## What we do NOT claim

- We are not unhackable.
- We are not certified (SOC2, ISO, etc.).
- We are not independently audited.
- We are not GDPR/CCPA compliant merely by having policies.

## Security contact

Report vulnerabilities to the email in `legal/security_policy.json` placeholder. See `legal/RESPONSIBLE_DISCLOSURE.md`.

## Security headers

Applied via `SecurityHeadersMiddleware`:
- `Content-Security-Policy`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy`
- `Strict-Transport-Security` (when `SESSION_COOKIE_SECURE=true`)
