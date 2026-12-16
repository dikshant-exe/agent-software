"""Authentication — sessions, API keys, agent credentials, and identity resolution.

Supports human users (password + session) and machine agents (API key auth).
Never exposes secret credentials to frontend code or logs.
"""

from __future__ import annotations

from typing import Optional

from . import config, security
from . import db


class AuthError(Exception):
    """Raised when authentication fails."""


class Identity:
    """Resolved caller identity."""

    def __init__(
        self,
        *,
        actor_type: str,  # "user", "agent", "system"
        actor_id: str,
        organization_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        actor_name: Optional[str] = None,
        scopes: Optional[list] = None,
        auth_method: str = "",
        roles: Optional[list] = None,
    ):
        self.actor_type = actor_type
        self.actor_id = actor_id
        self.organization_id = organization_id
        self.workspace_id = workspace_id
        self.actor_name = actor_name
        self.scopes = scopes or []
        self.auth_method = auth_method
        self.roles = tuple(roles or [])

    def to_dict(self) -> dict:
        return {
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "organization_id": self.organization_id,
            "workspace_id": self.workspace_id,
            "actor_name": self.actor_name,
            "scopes": self.scopes,
            "auth_method": self.auth_method,
            "roles": list(self.roles),
        }


def authenticate_user(email: str, password: str) -> Identity:
    """Authenticate a human user by email and password."""
    with db.cursor() as cur:
        cur.execute(
            "SELECT id, organization_id, password_hash, is_active, name, role "
            "FROM users WHERE email = ? AND deleted_at IS NULL",
            (email,),
        )
        row = cur.fetchone()
    if not row or not row["password_hash"]:
        raise AuthError("Invalid credentials")
    if not row["is_active"]:
        raise AuthError("Account is disabled")

    # stored as "hash$salt"
    try:
        key_hash, salt = row["password_hash"].split("$", 1)
    except ValueError:
        raise AuthError("Invalid credentials")

    if not security.verify_secret(password, key_hash, salt):
        raise AuthError("Invalid credentials")

    return Identity(
        actor_type="user",
        actor_id=row["id"],
        organization_id=row["organization_id"],
        actor_name=row["name"] or row["email"],
        auth_method="password",
        roles=[row["role"]],
    )


def authenticate_agent_api_key(api_key: str) -> Identity:
    """Authenticate an agent by API key."""
    if not config.API_KEY_PREFIX or not api_key.startswith(config.API_KEY_PREFIX):
        raise AuthError("Invalid API key format")

    with db.cursor() as cur:
        cur.execute(
            """
            SELECT ac.id, ac.agent_id, ac.key_hash, ac.scopes, a.organization_id,
                   a.workspace_id, a.name, a.status
            FROM agent_credentials ac
            JOIN agents a ON a.id = ac.agent_id
            WHERE ac.revoked_at IS NULL AND a.deleted_at IS NULL
        """
        )
        rows = cur.fetchall()

    for row in rows:
        try:
            key_hash, salt = row["key_hash"].split("$", 1)
        except ValueError:
            continue
        if security.verify_secret(api_key, key_hash, salt):
            if row["status"] != "active":
                raise AuthError("Agent is not active")
            scopes = []
            try:
                import json

                scopes = json.loads(row["scopes"] or "[]")
            except Exception:
                scopes = []
            return Identity(
                actor_type="agent",
                actor_id=row["agent_id"],
                organization_id=row["organization_id"],
                workspace_id=row["workspace_id"],
                actor_name=row["name"],
                scopes=scopes,
                auth_method="api_key",
            )

    raise AuthError("Invalid API key")


def authenticate_user_api_key(api_key: str) -> Identity:
    """Authenticate a human developer by API key."""
    if not api_key.startswith(config.API_KEY_PREFIX):
        raise AuthError("Invalid API key format")

    with db.cursor() as cur:
        cur.execute(
            """
            SELECT ak.id, ak.user_id, ak.key_hash, ak.scopes, u.organization_id,
                   u.name, u.is_active
            FROM api_keys ak
            JOIN users u ON u.id = ak.user_id
            WHERE ak.revoked_at IS NULL AND u.deleted_at IS NULL
        """
        )
        rows = cur.fetchall()

    for row in rows:
        try:
            key_hash, salt = row["key_hash"].split("$", 1)
        except ValueError:
            continue
        if security.verify_secret(api_key, key_hash, salt):
            if not row["is_active"]:
                raise AuthError("Account is disabled")
            import json

            scopes = json.loads(row["scopes"] or "[]")
            return Identity(
                actor_type="user",
                actor_id=row["user_id"],
                organization_id=row["organization_id"],
                actor_name=row["name"] or row["email"],
                scopes=scopes,
                auth_method="api_key",
            )

    raise AuthError("Invalid API key")


def create_session(user_id: str) -> str:
    """Create a session token for an authenticated user."""
    token = security.generate_token()
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, user_id, created_at, expires_at)
            VALUES (?, ?, ?, datetime('now', '+' || ? || ' seconds'))
            """,
            (token, user_id, security.current_timestamp(), config.SESSION_COOKIE_MAX_AGE),
        )
    return token


def validate_session(token: str) -> Optional[Identity]:
    """Validate a session token and return the user identity."""
    with db.cursor() as cur:
        cur.execute(
            """
            SELECT s.id, s.user_id, s.expires_at, u.organization_id, u.name, u.is_active
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.id = ? AND s.expires_at > datetime('now')
              AND u.deleted_at IS NULL
        """,
            (token,),
        )
        row = cur.fetchone()
    if not row or not row["is_active"]:
        return None
    return Identity(
        actor_type="user",
        actor_id=row["user_id"],
        organization_id=row["organization_id"],
        actor_name=row["name"] or row["email"],
        auth_method="session",
    )


def revoke_session(token: str) -> None:
    with db.transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (token,))


def create_agent_credential(agent_id: str, name: str, scopes: list) -> tuple[str, str]:
    """Create an API credential for an agent. Returns (full_key, key_id)."""
    full_key, prefix, stored = security.generate_api_key()
    credential_id = security.generate_id()
    import json

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO agent_credentials
              (id, agent_id, name, key_prefix, key_hash, scopes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                credential_id,
                agent_id,
                name,
                prefix,
                stored,
                json.dumps(scopes),
                security.current_timestamp(),
            ),
        )
    return full_key, credential_id


def create_user_api_key(user_id: str, organization_id: str, name: str, scopes: list) -> tuple[str, str]:
    """Create an API key for a human developer. Returns (full_key, key_id)."""
    full_key, prefix, stored = security.generate_api_key()
    key_id = security.generate_id()
    import json

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO api_keys
              (id, user_id, organization_id, name, key_prefix, key_hash, scopes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                key_id,
                user_id,
                organization_id,
                name,
                prefix,
                stored,
                json.dumps(scopes),
                security.current_timestamp(),
            ),
        )
    return full_key, key_id


def resolve_identity_from_request(environ: dict) -> Optional[Identity]:
    """Resolve caller identity from a WSGI environ.

    Checks (in order): session cookie, X-API-Key header, Authorization Bearer.
    Returns None if no valid authentication found (caller decides 401 vs anonymous).
    """
    # Session cookie
    cookie_header = environ.get("HTTP_COOKIE", "")
    for part in cookie_header.split(";"):
        part = part.strip()
        if part.startswith(f"{config.SESSION_COOKIE_NAME}="):
            token = part.split("=", 1)[1]
            try:
                return validate_session(token)
            except Exception:
                return None

    # X-API-Key header
    api_key = environ.get(f"HTTP_{config.API_KEY_HEADER.upper().replace('-', '_')}")
    if api_key:
        try:
            return authenticate_agent_api_key(api_key)
        except AuthError:
            try:
                return authenticate_user_api_key(api_key)
            except AuthError:
                return None

    # Authorization: Bearer
    auth_header = environ.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        try:
            return authenticate_agent_api_key(token)
        except AuthError:
            try:
                return authenticate_user_api_key(token)
            except AuthError:
                try:
                    return validate_session(token)
                except Exception:
                    return None

    return None


__all__ = [
    "AuthError",
    "Identity",
    "authenticate_user",
    "authenticate_agent_api_key",
    "authenticate_user_api_key",
    "create_session",
    "validate_session",
    "revoke_session",
    "create_agent_credential",
    "create_user_api_key",
    "resolve_identity_from_request",
]
