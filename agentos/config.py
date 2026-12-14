"""AgentOS — Production platform for AI agent infrastructure.

Configuration layer. All settings read from environment variables with
sensible local development defaults. Never hardcode secrets.
"""

from __future__ import annotations

import os
from typing import Optional


def env(key: str, default: Optional[str] = None) -> Optional[str]:
    return os.environ.get(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    return env(key, str(default)).lower() in ("1", "true", "yes", "on")


def env_int(key: str, default: int) -> int:
    try:
        return int(env(key, str(default)) or default)
    except (TypeError, ValueError):
        return default


def env_list(key: str, default: Optional[list] = None) -> list:
    raw = env(key)
    if not raw:
        return default or []
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

APP_NAME = env("APP_NAME", "AgentOS")
APP_VERSION = env("APP_VERSION", "1.0.0")
APP_ENV = env("APP_ENV", "development")
APP_DEBUG = env_bool("APP_DEBUG", True)
APP_URL = env("APP_URL", "http://localhost:8765")
APP_SECRET = env("APP_SECRET", "dev-secret-change-me-in-production")
HOST = env("HOST", "127.0.0.1")
PORT = env_int("PORT", 8765)

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DB_PATH = env("DB_PATH", "data/agentos.db")
DB_TIMEOUT = env_int("DB_TIMEOUT", 30)

# ---------------------------------------------------------------------------
# Auth / Sessions
# ---------------------------------------------------------------------------

SESSION_COOKIE_NAME = env("SESSION_COOKIE_NAME", "agentos_session")
SESSION_COOKIE_MAX_AGE = env_int("SESSION_COOKIE_MAX_AGE", 60 * 60 * 24 * 7)  # 7 days
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", False)
SESSION_COOKIE_SAMESITE = env("SESSION_COOKIE_SAMESITE", "Lax")
SESSION_COOKIE_HTTPONLY = env_bool("SESSION_COOKIE_HTTPONLY", True)

API_KEY_HEADER = env("API_KEY_HEADER", "X-API-Key")
API_KEY_PREFIX = env("API_KEY_PREFIX", "agentos_")

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

RATE_LIMIT_ENABLED = env_bool("RATE_LIMIT_ENABLED", True)
RATE_LIMIT_REQUESTS = env_int("RATE_LIMIT_REQUESTS", 120)
RATE_LIMIT_WINDOW = env_int("RATE_LIMIT_WINDOW", 60)  # seconds

# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

EXECUTION_TIMEOUT_DEFAULT = env_int("EXECUTION_TIMEOUT_DEFAULT", 300)  # seconds
EXECUTION_TIMEOUT_MAX = env_int("EXECUTION_TIMEOUT_MAX", 3600)
MAX_CONCURRENT_EXECUTIONS = env_int("MAX_CONCURRENT_EXECUTIONS", 10)
RECEIPT_RETENTION_DAYS = env_int("RECEIPT_RETENTION_DAYS", 90)

# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

FEATURE_BILLING = env_bool("FEATURE_BILLING", False)
FEATURE_EMAIL = env_bool("FEATURE_EMAIL", False)
FEATURE_WEBHOOKS = env_bool("FEATURE_WEBHOOKS", True)
FEATURE_MCP = env_bool("FEATURE_MCP", False)

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

# ---------------------------------------------------------------------------
# SEO / Site metadata
# ---------------------------------------------------------------------------

SITE_TITLE = env(
    "SITE_TITLE",
    "AgentOS — Execution Infrastructure for AI Agents",
)
SITE_DESCRIPTION = env(
    "SITE_DESCRIPTION",
    "AgentOS is the execution layer for AI agents: verifiable receipts, "
    "scoped permissions, human approval workflows, and observability for "
    "agent-native software.",
)
SITE_TWITTER_HANDLE = env("SITE_TWITTER_HANDLE", "@agentos")
SITE_OG_IMAGE = env("SITE_OG_IMAGE", f"{APP_URL}/static/img/og.png")
SITE_THEME_COLOR = env("SITE_THEME_COLOR", "#0f172a")

# ---------------------------------------------------------------------------
# Legal / compliance placeholders
# ---------------------------------------------------------------------------

COMPANY_NAME_PLACEHOLDER = env("COMPANY_NAME_PLACEHOLDER", "[Your Company]")
COMPANY_EMAIL_PLACEHOLDER = env("COMPANY_EMAIL_PLACEHOLDER", "legal@example.com")
COMPANY_ADDRESS_PLACEHOLDER = env(
    "COMPANY_ADDRESS_PLACEHOLDER",
    "[Company Address]",
)
SUPPORT_EMAIL = env("SUPPORT_EMAIL", "support@example.com")
SECURITY_EMAIL = env("SECURITY_EMAIL", "security@example.com")
LEGAL_EMAIL = env("LEGAL_EMAIL", "legal@example.com")

# ---------------------------------------------------------------------------
# Feature flags -> feature set
# ---------------------------------------------------------------------------

ENABLED_FEATURES = {
    "billing": FEATURE_BILLING,
    "email": FEATURE_EMAIL,
    "webhooks": FEATURE_WEBHOOKS,
    "mcp": FEATURE_MCP,
}


def is_feature_enabled(name: str) -> bool:
    return ENABLED_FEATURES.get(name, False)
