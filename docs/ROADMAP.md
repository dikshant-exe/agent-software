# Roadmap

## Short term (1–3 months)
- Publish Python and TypeScript SDKs.
- Add MCP server integration (FEATURE_MCP).
- Add billing/quota enforcement (FEATURE_BILLING).
- Add email notifications (FEATURE_EMAIL).
- Add OpenAPI spec at `/api/v1/openapi.json`.

## Medium term (3–6 months)
- PostgreSQL migration path.
- Horizontal scaling with shared database.
- Webhook delivery with retry and signature verification.
- Agent trust scoring based on execution receipt history.
- Workflow replay / execution replay.

## Long term (6+ months)
- Multi-region deployment.
- Agent sandboxing for untrusted capability code.
- Policy explainability UI.
- Cross-agent coordination primitives.

Items marked "feature flag" are gated behind `FEATURE_*` env vars and are not active by default.
