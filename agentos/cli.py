"""Command-line entry point for AgentOS."""

from __future__ import annotations

import argparse
import sys

from . import config, db
from .app import create_app, run_server


def init_command(args):
    db.init_db()
    print("Database initialized.")


def migrate_command(args):
    db.migrate()
    print("Migrations complete.")


def run_command(args):
    run_server(host=args.host, port=args.port)


def backup_command(args):
    from . import backup
    return backup.main(["--backup", "--out", args.out])


def restore_command(args):
    from . import backup
    return backup.main(["--restore", "--in", args.in_path])


def seed_command(args):
    """Seed the database with demo data for local development."""
    import json

    from . import security
    from .auth import (
        create_session,
        create_agent_credential,
        create_user_api_key,
    )
    from .capabilities import CapabilityRegistry
    from .permissions import PolicyEngine

    db.init_db()

    org_id = security.generate_id()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO organizations (id, name, slug, plan, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (org_id, "Demo Organization", "demo", "free", security.current_timestamp(), security.current_timestamp()),
        )
        conn.execute(
            "INSERT INTO workspaces (id, organization_id, name, slug, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (security.generate_id(), org_id, "Default Workspace", "default", security.current_timestamp(), security.current_timestamp()),
        )
        conn.execute(
            "INSERT INTO users (id, organization_id, email, password_hash, name, role, is_active, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (
                security.generate_id(),
                org_id,
                "demo@example.com",
                security.hash_secret("demo12345")[0] + "$" + security.hash_secret("demo12345")[1],
                "Demo User",
                "owner",
                security.current_timestamp(),
                security.current_timestamp(),
            ),
        )
        agent_id = security.generate_id()
        conn.execute(
            "INSERT INTO agents (id, organization_id, name, type, status, trust_score, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', 0.0, ?, ?)",
            (agent_id, org_id, "Demo Agent", "service", security.current_timestamp(), security.current_timestamp()),
        )

    # Seed capabilities
    registry = CapabilityRegistry(org_id)
    registry.create_capability(
        name="Echo",
        slug="echo",
        description="Echoes back a message",
        input_schema={"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]},
        output_schema={"type": "object", "properties": {"echoed": {"type": "string"}, "agent": {"type": "string"}}, "required": ["echoed", "agent"]},
        required_permissions=[],
        execution_constraints={},
    )
    registry.create_capability(
        name="Calculate",
        slug="calculate",
        description="Evaluate a safe arithmetic expression",
        input_schema={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
        output_schema={"type": "object", "properties": {"expression": {"type": "string"}, "result": {"type": ["number", "string"]}}, "required": ["expression", "result"]},
        required_permissions=[],
        execution_constraints={},
    )

    # Create API key for demo agent
    full_key, _ = create_agent_credential(agent_id, "Demo Agent Key", ["execute:capability"])
    print(f"Organization: demo")
    print(f"Demo Agent API Key: {full_key}")
    print(f"Demo User: demo@example.com / demo12345")

    # Bootstrap a demo policy so the seeded capabilities are executable by
    # the demo agent (authorization is fail-closed by default).
    from .permissions import PolicyEngine
    engine = PolicyEngine(org_id)
    # permission + policy rows are created directly so the engine can evaluate them.
    perm_id = security.generate_id()
    policy_id = security.generate_id()
    now = security.current_timestamp()
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO permissions (id, organization_id, name, slug, resource_type, action, conditions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (perm_id, org_id, "Execute demo capabilities", "execute-demo-capabilities", "capability", "execute", "{}", now),
        )
        conn.execute(
            "INSERT INTO policies (id, organization_id, name, subject_type, subject_id, permission_id, effect, conditions, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 'allow', '{}', ?, ?)",
            (policy_id, org_id, "Demo agent can execute demo capabilities", "agent", agent_id, perm_id, now, now),
        )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentos", description="AgentOS CLI")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize database").set_defaults(func=init_command)
    sub.add_parser("migrate", help="Run migrations").set_defaults(func=migrate_command)
    sub.add_parser("seed", help="Seed demo data").set_defaults(func=seed_command)

    run_parser = sub.add_parser("run", help="Run development server")
    run_parser.add_argument("--host", default=config.HOST)
    run_parser.add_argument("--port", type=int, default=config.PORT)
    run_parser.set_defaults(func=run_command)

    backup_parser = sub.add_parser("backup", help="Backup the database")
    backup_parser.add_argument("--out", help="Output path for backup")
    backup_parser.set_defaults(func=backup_command)

    restore_parser = sub.add_parser("restore", help="Restore the database")
    restore_parser.add_argument("--in", dest="in_path", required=True, help="Input backup path")
    restore_parser.set_defaults(func=restore_command)

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
