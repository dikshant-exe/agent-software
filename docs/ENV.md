# Environment variable reference

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | AgentOS | Application name |
| `APP_VERSION` | 1.0.0 | Version |
| `APP_ENV` | development | Environment (development/production) |
| `APP_DEBUG` | true | Debug mode |
| `APP_URL` | http://localhost:8765 | Base URL (used for SEO/canonical) |
| `APP_SECRET` | dev-secret-change-me | App signing secret (change in prod) |
| `HOST` | 127.0.0.1 | Bind host |
| `PORT` | 8765 | Bind port |
| `DB_PATH` | data/agentos.db | SQLite database path |
| `DB_TIMEOUT` | 30 | DB timeout seconds |
| `SESSION_COOKIE_NAME` | agentos_session | Session cookie name |
| `SESSION_COOKIE_MAX_AGE` | 604800 | Session max age (seconds) |
| `SESSION_COOKIE_SECURE` | false | Secure cookie flag (true in prod with HTTPS) |
| `SESSION_COOKIE_SAMESITE` | Lax | Cookie SameSite |
| `API_KEY_HEADER` | X-API-Key | API key header name |
| `API_KEY_PREFIX` | agentos_ | API key prefix |
| `RATE_LIMIT_ENABLED` | true | Enable rate limiting |
| `RATE_LIMIT_REQUESTS` | 120 | Requests per window |
| `RATE_LIMIT_WINDOW` | 60 | Rate limit window (seconds) |
| `EXECUTION_TIMEOUT_DEFAULT` | 300 | Default execution timeout (seconds) |
| `EXECUTION_TIMEOUT_MAX` | 3600 | Max execution timeout |
| `MAX_CONCURRENT_EXECUTIONS` | 10 | Max concurrent executions |
| `RECEIPT_RETENTION_DAYS` | 90 | Receipt retention days |
| `FEATURE_BILLING` | false | Enable billing |
| `FEATURE_EMAIL` | false | Enable email |
| `FEATURE_WEBHOOKS` | true | Enable webhooks |
| `FEATURE_MCP` | false | Enable MCP |
| `SITE_TITLE` | AgentOS — Execution Infrastructure for AI Agents | Site title |
| `SITE_DESCRIPTION` | ... | Site description |
| `SITE_TWITTER_HANDLE` | @agentos | Twitter handle |
| `SITE_OG_IMAGE` | {APP_URL}/static/img/og.png | Open Graph image |
| `SITE_THEME_COLOR` | #0f172a | Theme color |
| `COMPANY_NAME_PLACEHOLDER` | [Your Company] | Legal placeholder |
| `COMPANY_EMAIL_PLACEHOLDER` | legal@example.com | Legal placeholder |
| `COMPANY_ADDRESS_PLACEHOLDER` | [Company Address] | Legal placeholder |
| `SUPPORT_EMAIL` | support@example.com | Support email |
| `SECURITY_EMAIL` | security@example.com | Security contact |
| `LEGAL_EMAIL` | legal@example.com | Legal contact |
| `ALLOWED_HOSTS` | localhost,127.0.0.1 | Allowed hosts |
