"""AgentOS WSGI application factory.

Combines the web frontend and REST API into a single WSGI application with
security middleware applied.
"""

from __future__ import annotations

from . import config, db
from . import security_middleware
from .api import application as api_app
from .web import web_app


def create_app():
    """Build the WSGI application."""
    # Initialize database on startup
    db.init_db()

    # Reject insecure production configuration before serving traffic.
    if config.APP_ENV == "production":
        config.require_production_config()

    def app(environ, start_response):
        path = environ.get("PATH_INFO", "")

        # Route to API for /api/ paths
        if path.startswith("/api/"):
            environ_agent_path = path[len("/api/"):]
            environ["PATH_INFO"] = "/" + environ_agent_path
            return api_app(environ, start_response)

        # Everything else goes to the web frontend
        return web_app(environ, start_response)

    # Wrap with security headers middleware (rate limiting already in api_app)
    return security_middleware.SecurityHeadersMiddleware(app)


application = create_app()


def run_server(host: str = None, port: int = None):
    """Run a development server (stdlib WSGI)."""
    from wsgiref.simple_server import make_server

    host = host or config.HOST
    port = port or config.PORT
    httpd = make_server(host, port, create_app())
    print(f"AgentOS running on http://{host}:{port}")
    print(f"Environment: {config.APP_ENV}")
    httpd.serve_forever()


if __name__ == "__main__":
    run_server()
