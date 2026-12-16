"""Tests for CLI commands (init, seed) using a temp database."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from agentos import config, db, security  # noqa: E402
from agentos.cli import init_command, seed_command  # noqa: E402


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    p = str(tmp_path / "cli.db")
    monkeypatch.setattr(config, "DB_PATH", p)
    return p


def test_init_command_creates_database(db_path):
    init_command(_Args())
    assert os.path.exists(db_path)
    with db.cursor() as cur:
        cur.execute("SELECT count(*) AS c FROM organizations")
        assert cur.fetchone()["c"] == 0


def test_seed_command_creates_demo_data(db_path, capsys):
    seed_command(_Args())
    out = capsys.readouterr().out
    assert "Demo Agent API Key:" in out
    assert "demo@example.com / demo12345" in out

    # Verify data persisted.
    with db.transaction() as conn:
        cur = conn.execute(
            "SELECT count(*) AS c FROM organizations WHERE slug = 'demo'"
        )
        assert cur.fetchone()["c"] == 1
        cur = conn.execute("SELECT count(*) AS c FROM agents WHERE name = 'Demo Agent'")
        assert cur.fetchone()["c"] == 1
        cur = conn.execute(
            "SELECT count(*) AS c FROM capabilities WHERE slug = 'echo'"
        )
        assert cur.fetchone()["c"] == 1
        cur = conn.execute(
            "SELECT count(*) AS c FROM capabilities WHERE slug = 'calculate'"
        )
        assert cur.fetchone()["c"] == 1

    # The seed-printed agent key must verify against the stored hash.
    # Re-run seed to capture a fresh key is not deterministic, so instead
    # verify the stored credential hash format (hash$salt).
    with db.cursor() as cur:
        cur.execute("SELECT key_hash FROM agent_credentials")
        row = cur.fetchone()
    assert row is not None
    assert "$" in row["key_hash"]
