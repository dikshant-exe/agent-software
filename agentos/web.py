"""Web frontend routes — server-rendered HTML for the AgentOS dashboard.

All pages connect to real backend functionality. No mock data.
"""

from __future__ import annotations

import html
import json
import mimetypes
import os
from pathlib import Path
from typing import Callable, Optional

from . import auth, config, db, seo
from .auth import AuthError, Identity
from .capabilities import CapabilityRegistry
from .execution import ExecutionEngine
from .workflows import WorkflowEngine
from .audit import AuditExplorer

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"


class WebError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def render_template(name: str, **context) -> str:
    """Read a template file and replace {{ placeholder }} values."""
    path = TEMPLATES_DIR / name
    if not path.exists():
        raise WebError(404, f"Template not found: {name}")
    template = path.read_text(encoding="utf-8")
    for key, value in context.items():
        if isinstance(value, (dict, list)):
            template = template.replace(f"{{{{ {key} }}}}", json.dumps(value))
        else:
            template = template.replace(f"{{{{ {key} }}}}", str(value or ""))
    return template


def require_auth(environ) -> Identity:
    identity = auth.resolve_identity_from_request(environ)
    if not identity:
        raise WebError(401, "Authentication required")
    return identity


def require_org(identity: Identity) -> str:
    if not identity.organization_id:
        raise WebError(403, "No organization context")
    return identity.organization_id


def html_response(body: str, status: int = 200, headers: Optional[dict] = None):
    encoded = body.encode("utf-8")
    h = [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(encoded)))]
    if headers:
        h.extend(list(headers.items()))
    return str(status), h, encoded


def static_file(environ, start_response):
    path = environ.get("PATH_INFO", "")
    rel = path[len("/static/"):]
    file_path = STATIC_DIR / rel
    if not file_path.is_file():
        return not_found(environ, start_response)
    content_type, _ = mimetypes.guess_type(str(file_path))
    content_type = content_type or "application/octet-stream"
    data = file_path.read_bytes()
    headers = [
        ("Content-Type", content_type),
        ("Content-Length", str(len(data))),
        ("Cache-Control", "public, max-age=31536000, immutable"),
    ]
    start_response("200 OK", headers)
    return [data]


def not_found(environ, start_response):
    body = render_template("404.html", title="Page Not Found", site_title=config.SITE_TITLE)
    status, headers, encoded = html_response(body, status=404)
    start_response(status, headers)
    return [encoded]


def forbidden(environ, start_response):
    body = render_template("403.html", title="Forbidden", site_title=config.SITE_TITLE)
    status, headers, encoded = html_response(body, status=403)
    start_response(status, headers)
    return [encoded]


def server_error(environ, start_response):
    body = render_template("500.html", title="Server Error", site_title=config.SITE_TITLE)
    status, headers, encoded = html_response(body, status=500)
    start_response(status, headers)
    return [encoded]


# ----- Page handlers -----

def landing(environ, start_response):
    meta = seo.SEOMeta(
        title=config.SITE_TITLE,
        description=config.SITE_DESCRIPTION,
        path="/",
        noindex=False,
    )
    body = render_template(
        "landing.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        structured_data=seo.structured_data_organization() + seo.structured_data_software_application(),
        site_title=config.SITE_TITLE,
        site_description=config.SITE_DESCRIPTION,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def login(environ, start_response):
    identity = auth.resolve_identity_from_request(environ)
    if identity:
        start_response("302 Found", [("Location", "/dashboard"), ("Content-Length", "0")])
        return []
    meta = seo.SEOMeta(title="Sign In — AgentOS", description="Sign in to your AgentOS workspace", path="/auth/login", noindex=True)
    body = render_template(
        "login.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def dashboard(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    engine = ExecutionEngine(org_id)
    tasks = engine.list_tasks(limit=5)
    executions = engine.list_executions(limit=5)
    explorer = AuditExplorer(org_id)
    events = explorer.list_events(limit=5)
    meta = seo.SEOMeta(title="Dashboard — AgentOS", description="Your AgentOS workspace overview", path="/dashboard", noindex=True)
    body = render_template(
        "dashboard.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        user_name=identity.actor_name or "User",
        org_id=org_id,
        tasks_json=json.dumps(tasks),
        executions_json=json.dumps(executions),
        events_json=json.dumps(events),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def agents_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    from .auth import db as db_module
    with db.cursor() as cur:
        cur.execute(
            "SELECT * FROM agents WHERE organization_id = ? ORDER BY created_at DESC",
            (org_id,),
        )
        agents = [dict(row) for row in cur.fetchall()]
    meta = seo.SEOMeta(title="Agents — AgentOS", description="Manage your AI agents", path="/agents", noindex=True)
    body = render_template(
        "agents.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        agents_json=json.dumps(agents),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def capabilities_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    registry = CapabilityRegistry(org_id)
    capabilities = registry.list_capabilities()
    meta = seo.SEOMeta(title="Capability Registry — AgentOS", description="Discover available agent capabilities", path="/capabilities", noindex=True)
    body = render_template(
        "capabilities.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        capabilities_json=json.dumps(capabilities),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def execution_console(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    engine = ExecutionEngine(org_id)
    executions = engine.list_executions(limit=20)
    meta = seo.SEOMeta(title="Execution Console — AgentOS", description="Execute and monitor agent operations", path="/executions", noindex=True)
    body = render_template(
        "execution_console.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        executions_json=json.dumps(executions),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def workflows_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    engine = WorkflowEngine(org_id)
    workflows = engine.list_workflows()
    meta = seo.SEOMeta(title="Workflows — AgentOS", description="Multi-step agent workflows", path="/workflows", noindex=True)
    body = render_template(
        "workflows.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        workflows_json=json.dumps(workflows),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def approvals_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    engine = ExecutionEngine(org_id)
    approvals = engine.list_approvals()
    meta = seo.SEOMeta(title="Approval Centre — AgentOS", description="Review and approve agent operations", path="/approvals", noindex=True)
    body = render_template(
        "approvals.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        approvals_json=json.dumps(approvals),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def receipts_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    meta = seo.SEOMeta(title="Receipts — AgentOS", description="Execution receipts", path="/receipts", noindex=True)
    body = render_template(
        "receipts.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def audit_explorer(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    explorer = AuditExplorer(org_id)
    events = explorer.list_events(limit=50)
    meta = seo.SEOMeta(title="Audit Explorer — AgentOS", description="Immutable audit log", path="/audit", noindex=True)
    body = render_template(
        "audit_explorer.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        events_json=json.dumps(events),
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def api_docs(environ, start_response):
    meta = seo.SEOMeta(title="API Documentation — AgentOS", description="REST API reference", path="/api/docs", noindex=True)
    body = render_template(
        "api_docs.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def settings_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    meta = seo.SEOMeta(title="Organization Settings — AgentOS", description="Workspace settings", path="/settings", noindex=True)
    body = render_template(
        "settings.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        org_id=org_id,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def profile_page(environ, start_response):
    identity = require_auth(environ)
    meta = seo.SEOMeta(title="Profile — AgentOS", description="User profile settings", path="/profile", noindex=True)
    body = render_template(
        "profile.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        user_name=identity.actor_name or "User",
        user_id=identity.actor_id,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def usage_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    meta = seo.SEOMeta(title="Usage & Limits — AgentOS", description="Track your resource usage", path="/usage", noindex=True)
    body = render_template(
        "usage.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        org_id=org_id,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def security_page(environ, start_response):
    identity = require_auth(environ)
    org_id = require_org(identity)
    meta = seo.SEOMeta(title="Security Settings — AgentOS", description="API keys and security", path="/security", noindex=True)
    body = render_template(
        "security.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
        org_id=org_id,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def notifications_page(environ, start_response):
    identity = require_auth(environ)
    meta = seo.SEOMeta(title="Notifications — AgentOS", description="Your notifications", path="/notifications", noindex=True)
    body = render_template(
        "notifications.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


def system_status(environ, start_response):
    meta = seo.SEOMeta(title="System Status — AgentOS", description="Platform health", path="/status", noindex=False)
    body = render_template(
        "system_status.html",
        title=meta.title_tag(),
        seo_tags=meta.all_tags(),
        site_title=config.SITE_TITLE,
    )
    status, headers, encoded = html_response(body)
    start_response(status, headers)
    return [encoded]


# ----- Legal pages -----

def legal_page(name: str):
    def handler(environ, start_response):
        meta = seo.SEOMeta(
            title=f"{name.replace('_', ' ').title()} — AgentOS",
            description=f"AgentOS {name.replace('_', ' ')}",
            path=f"/legal/{name}",
            noindex=False,
        )
        body = render_template(
            f"legal/{name}.html",
            title=meta.title_tag(),
            seo_tags=meta.all_tags(),
            site_title=config.SITE_TITLE,
            company_name=config.COMPANY_NAME_PLACEHOLDER,
            company_email=config.COMPANY_EMAIL_PLACEHOLDER,
            company_address=config.COMPANY_ADDRESS_PLACEHOLDER,
            support_email=config.SUPPORT_EMAIL,
            security_email=config.SECURITY_EMAIL,
            legal_email=config.LEGAL_EMAIL,
            app_url=config.APP_URL,
        )
        status, headers, encoded = html_response(body)
        start_response(status, headers)
        return [encoded]
    return handler


# ----- SEO / public infrastructure -----

def sitemap(environ, start_response):
    public_routes = ["/", "/auth/login", "/api/docs", "/status"]
    xml = seo.sitemap_xml(public_routes)
    data = xml.encode("utf-8")
    headers = [("Content-Type", "application/xml"), ("Content-Length", str(len(data)))]
    start_response("200 OK", headers)
    return [data]


def robots(environ, start_response):
    data = seo.robots_txt().encode("utf-8")
    headers = [("Content-Type", "text/plain"), ("Content-Length", str(len(data)))]
    start_response("200 OK", headers)
    return [data]


# ----- Route table -----

ROUTES = [
    ("GET", "/", landing),
    ("GET", "/sitemap.xml", sitemap),
    ("GET", "/robots.txt", robots),
    ("GET", "/auth/login", login),
    ("GET", "/dashboard", dashboard),
    ("GET", "/agents", agents_page),
    ("GET", "/capabilities", capabilities_page),
    ("GET", "/executions", execution_console),
    ("GET", "/workflows", workflows_page),
    ("GET", "/approvals", approvals_page),
    ("GET", "/receipts", receipts_page),
    ("GET", "/audit", audit_explorer),
    ("GET", "/api/docs", api_docs),
    ("GET", "/settings", settings_page),
    ("GET", "/profile", profile_page),
    ("GET", "/usage", usage_page),
    ("GET", "/security", security_page),
    ("GET", "/notifications", notifications_page),
    ("GET", "/status", system_status),
    ("GET", "/legal/terms_of_service", legal_page("terms_of_service")),
    ("GET", "/legal/privacy_policy", legal_page("privacy_policy")),
    ("GET", "/legal/cookie_policy", legal_page("cookie_policy")),
    ("GET", "/legal/acceptable_use_policy", legal_page("acceptable_use_policy")),
    ("GET", "/legal/security_policy", legal_page("security_policy")),
    ("GET", "/legal/responsible_disclosure", legal_page("responsible_disclosure")),
    ("GET", "/static/<path:file>", static_file),
]


def match_route(method: str, path: str):
    for route_method, route_path, handler in ROUTES:
        if route_method != method:
            continue
        if route_path == path:
            return handler, {}
        if "<path:file>" in route_path:
            prefix = route_path.split("<path:file>")[0]
            if path.startswith(prefix):
                return handler, {"file": path[len(prefix):]}
    return None, None


def web_app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "")

    # Static files
    if path.startswith("/static/"):
        return static_file(environ, start_response)

    handler, params = match_route(method, path)
    if handler is None:
        return not_found(environ, start_response)

    try:
        return handler(environ, start_response)
    except WebError as exc:
        if exc.status_code == 401:
            start_response("302 Found", [("Location", "/auth/login"), ("Content-Length", "0")])
            return []
        if exc.status_code == 403:
            return forbidden(environ, start_response)
        return not_found(environ, start_response)
    except AuthError:
        start_response("302 Found", [("Location", "/auth/login"), ("Content-Length", "0")])
        return []
    except Exception:  # noqa: BLE001
        return server_error(environ, start_response)


__all__ = [
    "web_app",
    "not_found",
    "forbidden",
    "server_error",
    "render_template",
    "html_response",
]
