"""REST API v1 — versioned, versioned endpoints for agents and developers.

All API responses are JSON with consistent error shapes.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from . import auth, config, db, security
from .auth import AuthError, Identity
from .capabilities import CapabilityRegistry, CapabilityNotFoundError
from .execution import (
    ExecutionEngine,
    ApprovalRequiredError,
    ExecutionNotFoundError,
    TaskNotFoundError,
)
from .workflows import WorkflowEngine, WorkflowNotFoundError
from .audit import AuditExplorer
from .security_middleware import apply_security_middleware


class APIError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def json_response(data: Any, status: int = 200) -> tuple[str, list, bytes]:
    body = json.dumps(data, separators=(",", ":")).encode("utf-8")
    headers = [
        ("Content-Type", "application/json"),
        ("Content-Length", str(len(body))),
    ]
    return str(status), headers, body


def error_response(status_code: int, code: str, message: str) -> tuple[str, list, bytes]:
    return json_response(
        {"error": code, "message": message, "status_code": status_code},
        status=status_code,
    )


class APIRouter:
    def __init__(self):
        self.routes: list[tuple[str, str, Callable]] = []

    def add(self, method: str, path: str, handler: Callable):
        self.routes.append((method.upper(), path, handler))

    def match(self, method: str, path: str):
        for route_method, route_path, handler in self.routes:
            if route_method != method:
                continue
            params = self._match_path(route_path, path)
            if params is not None:
                return handler, params
        return None, None

    @staticmethod
    def _match_path(pattern: str, path: str):
        pattern_parts = pattern.strip("/").split("/")
        path_parts = path.strip("/").split("/")
        if len(pattern_parts) != len(path_parts):
            return None
        params: dict[str, str] = {}
        for p_part, path_part in zip(pattern_parts, path_parts):
            if p_part.startswith("{") and p_part.endswith("}"):
                params[p_part[1:-1]] = path_part
            elif p_part != path_part:
                return None
        return params


def create_api_router() -> APIRouter:
    router = APIRouter()

    # ----- Capabilities -----
    def list_caps(environ, identity):
        org_id = identity.organization_id
        registry = CapabilityRegistry(org_id)
        caps = registry.list_capabilities()
        return json_response({"capabilities": caps, "count": len(caps)})

    def get_cap(environ, identity, capability_id):
        org_id = identity.organization_id
        registry = CapabilityRegistry(org_id)
        try:
            cap = registry.get_capability(capability_id)
        except CapabilityNotFoundError:
            return error_response(404, "not_found", "Capability not found")
        return json_response({"capability": cap})

    router.add("GET", "/v1/capabilities", list_caps)
    router.add("GET", "/v1/capabilities/{capability_id}", get_cap)

    # ----- Tasks -----
    def list_tasks(environ, identity):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        tasks = engine.list_tasks()
        return json_response({"tasks": tasks, "count": len(tasks)})

    def create_task(environ, identity):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        try:
            body = _read_body(environ)
        except Exception:
            return error_response(400, "invalid_json", "Invalid request body")
        try:
            task = engine.create_task(
                identity=identity,
                workspace_id=body.get("workspace_id"),
                capability_id=body["capability_id"],
                name=body["name"],
                input_payload=body.get("input_payload", {}),
                description=body.get("description"),
                priority=body.get("priority", 0),
                requires_approval=body.get("requires_approval", False),
                timeout_seconds=body.get("timeout_seconds", 300),
                idempotency_key=body.get("idempotency_key"),
            )
        except KeyError as exc:
            return error_response(400, "missing_field", f"Missing field: {exc}")
        except ApprovalRequiredError as exc:
            return error_response(403, "approval_required", str(exc))
        except ExecutionError as exc:
            return error_response(400, "execution_error", str(exc))
        except PermissionError as exc:
            return error_response(403, "forbidden", str(exc))
        return json_response({"task": task}, status=201)

    def get_task(environ, identity, task_id):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        try:
            task = engine.get_task(task_id)
        except TaskNotFoundError:
            return error_response(404, "not_found", "Task not found")
        return json_response({"task": task})

    router.add("GET", "/v1/tasks", list_tasks)
    router.add("POST", "/v1/tasks", create_task)
    router.add("GET", "/v1/tasks/{task_id}", get_task)

    # ----- Execute task -----
    def execute_task(environ, identity, task_id):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        idempotency_key = environ.get("HTTP_X_IDEMPOTENCY_KEY")
        try:
            execution = engine.execute_task(
                identity=identity,
                task_id=task_id,
                idempotency_key=idempotency_key,
            )
        except TaskNotFoundError:
            return error_response(404, "not_found", "Task not found")
        except ApprovalRequiredError as exc:
            return error_response(403, "approval_required", str(exc))
        except ExecutionError as exc:
            return error_response(400, "execution_error", str(exc))
        except PermissionError as exc:
            return error_response(403, "forbidden", str(exc))
        return json_response({"execution": execution})

    def get_execution(environ, identity, execution_id):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        try:
            execution = engine.get_execution(execution_id)
        except ExecutionNotFoundError:
            return error_response(404, "not_found", "Execution not found")
        return json_response({"execution": execution})

    def list_executions(environ, identity):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        executions = engine.list_executions()
        return json_response({"executions": executions, "count": len(executions)})

    router.add("POST", "/v1/tasks/{task_id}/execute", execute_task)
    router.add("GET", "/v1/executions/{execution_id}", get_execution)
    router.add("GET", "/v1/executions", list_executions)

    # ----- Receipts -----
    def get_receipt(environ, identity, receipt_id):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        try:
            receipt = engine.generate_receipt(receipt_id) if False else None
        except Exception:
            pass
        # Actually verify existing receipt
        from .execution import ExecutionEngine as EE
        eng = EE(org_id)
        try:
            verification = eng.verify_receipt(receipt_id)
        except ExecutionNotFoundError:
            return error_response(404, "not_found", "Receipt not found")
        return json_response(verification)

    def list_receipts(environ, identity):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        # List receipts via executions query (receipts tied to executions)
        receipts = []
        with db.cursor() as cur:
            cur.execute(
                "SELECT r.id, r.execution_id, r.receipt_hash, r.created_at, r.revoked_at, e.task_id, e.agent_id, e.status "
                "FROM execution_receipts r JOIN executions e ON e.id = r.execution_id "
                "WHERE r.organization_id = ? ORDER BY r.created_at DESC LIMIT ? OFFSET ?",
                (org_id, 100, 0),
            )
            for row in cur.fetchall():
                receipts.append(dict(row))
        return json_response({"receipts": receipts, "count": len(receipts)})

    router.add("GET", "/v1/receipts/{receipt_id}", get_receipt)
    router.add("GET", "/v1/receipts", list_receipts)

    # ----- Approvals -----
    def list_approvals(environ, identity):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        approvals = engine.list_approvals()
        return json_response({"approvals": approvals, "count": len(approvals)})

    def decide_approval(environ, identity, approval_id):
        org_id = identity.organization_id
        engine = ExecutionEngine(org_id)
        try:
            body = _read_body(environ)
        except Exception:
            return error_response(400, "invalid_json", "Invalid request body")
        approved = body.get("approved", False)
        comment = body.get("comment")
        try:
            # Need to find task_id from approval_id first
            with db.cursor() as cur:
                cur.execute(
                    "SELECT task_id FROM approvals WHERE id = ? AND organization_id = ?",
                    (approval_id, org_id),
                )
                row = cur.fetchone()
            if not row:
                return error_response(404, "not_found", "Approval not found")
            task = engine.approve_task(
                task_id=row["task_id"],
                approver_identity=identity,
                approved=approved,
                comment=comment,
            )
        except PermissionError as exc:
            return error_response(403, "forbidden", str(exc))
        except ExecutionError as exc:
            return error_response(400, "execution_error", str(exc))
        return json_response({"task": task})

    router.add("GET", "/v1/approvals", list_approvals)
    router.add("POST", "/v1/approvals/{approval_id}/decide", decide_approval)

    # ----- Audit -----
    def list_audit(environ, identity):
        org_id = identity.organization_id
        explorer = AuditExplorer(org_id)
        events = explorer.list_events()
        return json_response({"events": events, "count": len(events)})

    router.add("GET", "/v1/audit", list_audit)

    # ----- Auth -----
    def login(environ, identity=None):
        try:
            body = _read_body(environ)
        except Exception:
            return error_response(400, "invalid_json", "Invalid request body")
        email = body.get("email")
        password = body.get("password")
        if not email or not password:
            return error_response(400, "missing_field", "email and password are required")
        try:
            ident = auth.authenticate_user(email, password)
        except AuthError:
            return error_response(401, "invalid_credentials", "Invalid email or password")
        token = auth.create_session(ident.actor_id)
        return json_response({
            "token": token,
            "user": {
                "id": ident.actor_id,
                "name": ident.actor_name,
                "email": email,
                "organization_id": ident.organization_id,
            },
        })

    def me(environ, identity):
        return json_response({"user": identity.to_dict()})

    def logout(environ, identity=None):
        cookie_header = environ.get("HTTP_COOKIE", "")
        for part in cookie_header.split(";"):
            part = part.strip()
            if part.startswith(f"{config.SESSION_COOKIE_NAME}="):
                token = part.split("=", 1)[1]
                try:
                    auth.revoke_session(token)
                except Exception:
                    pass
                break
        return json_response({"ok": True})

    router.add("POST", "/v1/auth/login", login)
    router.add("GET", "/v1/auth/me", me)
    router.add("POST", "/v1/auth/logout", logout)

    # ----- Health -----
    def health(environ, identity=None):
        db_ok = False
        try:
            with db.cursor() as cur:
                cur.execute("SELECT 1")
                db_ok = cur.fetchone() is not None
        except Exception:
            db_ok = False
        status = "ok" if db_ok else "degraded"
        return json_response(
            {"status": status, "service": "agentos-api", "database": db_ok},
            status=200 if db_ok else 503,
        )

    def list_api_keys(environ, identity):
        org_id = identity.organization_id
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, name, key_prefix, last_used_at, expires_at, created_at, revoked_at "
                "FROM api_keys WHERE user_id = ? AND organization_id = ? ORDER BY created_at DESC",
                (identity.actor_id, org_id),
            )
            keys = [dict(row) for row in cur.fetchall()]
        return json_response({"api_keys": keys, "count": len(keys)})

    def create_api_key(environ, identity):
        try:
            body = _read_body(environ)
        except Exception:
            return error_response(400, "invalid_json", "Invalid request body")
        name = body.get("name")
        if not name:
            return error_response(400, "missing_field", "name is required")
        scopes = body.get("scopes", [])
        full_key, key_id = auth.create_user_api_key(
            identity.actor_id, identity.organization_id, name, scopes
        )
        # Return full key ONLY once
        return json_response({
            "api_key": full_key,
            "key_id": key_id,
            "warning": "Store this key now — it will not be shown again",
        }, status=201)

    def revoke_api_key(environ, identity, key_id):
        org_id = identity.organization_id
        with db.cursor() as cur:
            cur.execute(
                "SELECT id FROM api_keys WHERE id = ? AND user_id = ? AND organization_id = ? AND revoked_at IS NULL",
                (key_id, identity.actor_id, org_id),
            )
            if not cur.fetchone():
                return error_response(404, "not_found", "API key not found")
        with db.transaction() as conn:
            conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE id = ?",
                (security.current_timestamp(), key_id),
            )
        return json_response({"ok": True})

    router.add("GET", "/v1/health", health)
    router.add("GET", "/v1/auth/api-keys", list_api_keys)
    router.add("POST", "/v1/auth/api-keys", create_api_key)
    router.add("DELETE", "/v1/auth/api-keys/{key_id}", revoke_api_key)

    return router


def _read_body(environ: dict) -> dict:
    length = int(environ.get("CONTENT_LENGTH", 0) or 0)
    raw = environ["wsgi.input"].read(length) if length else b"{}"
    return json.loads(raw.decode("utf-8") or "{}")


def resolve_api_identity(environ: dict) -> Identity:
    identity = auth.resolve_identity_from_request(environ)
    if not identity:
        raise AuthError("Authentication required")
    return identity


def api_app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "")

    # CORS preflight
    if method == "OPTIONS":
        body = b""
        start_response(
            "204 No Content",
            [
                ("Access-Control-Allow-Origin", "*"),
                ("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS"),
                ("Access-Control-Allow-Headers", "Content-Type, X-API-Key, Authorization, X-Idempotency-Key"),
                ("Access-Control-Max-Age", "86400"),
                ("Content-Length", "0"),
            ],
        )
        return [body]

    try:
        identity = resolve_api_identity(environ)
    except AuthError:
        return error_response(401, "unauthorized", "Authentication required")(environ, start_response)

    router = create_api_router()
    handler, params = router.match(method, path)
    if handler is None:
        return error_response(404, "not_found", "API endpoint not found")(environ, start_response)

    try:
        result = handler(environ, identity, **params) if params else handler(environ, identity)
    except APIError as exc:
        return error_response(exc.status_code, exc.code, exc.message)(environ, start_response)
    except AuthError:
        return error_response(401, "unauthorized", "Authentication required")(environ, start_response)
    except PermissionError as exc:
        return error_response(403, "forbidden", str(exc))(environ, start_response)

    status, headers, body = result
    # Add CORS headers
    headers = list(headers)
    headers.append(("Access-Control-Allow-Origin", "*"))
    headers.append(("Access-Control-Allow-Credentials", "true"))
    start_response(status, headers)
    return [body]


# Wrap with security middleware
application = apply_security_middleware(api_app)

__all__ = [
    "APIError",
    "APIRouter",
    "create_api_router",
    "api_app",
    "application",
    "json_response",
    "error_response",
]
