#!/usr/bin/env python3
"""AgentOS backup and restore utility.

Backs up the SQLite database and writes a manifest. Restore by pointing
DB_PATH at the backup file and restarting.

Usage:
    python -m agentos.backup --backup --out /backups/agentos-$(date +%F).db
    python -m agentos.backup --restore --in /backups/agentos-2026-01-01.db
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime, timezone

from . import config, db


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def backup(out_path: str) -> dict:
    """Create a consistent backup of the database."""
    src = config.DB_PATH
    if not os.path.exists(src):
        print(f"Database not found: {src}", file=sys.stderr)
        sys.exit(1)

    # Use SQLite backup API for a consistent snapshot
    src_conn = sqlite3.connect(src)
    dst_conn = sqlite3.connect(out_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": src,
        "backup": out_path,
        "sha256": sha256_file(out_path),
        "app_version": config.APP_VERSION,
    }
    manifest_path = out_path + ".manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(f"Backup written to {out_path}")
    print(f"Manifest: {manifest_path}")
    print(f"SHA-256: {manifest['sha256']}")
    return manifest


def restore(in_path: str) -> None:
    """Restore a backup into the configured DB_PATH."""
    if not os.path.exists(in_path):
        print(f"Backup not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    # Verify manifest if present
    manifest_path = in_path + ".manifest.json"
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        actual = sha256_file(in_path)
        if actual != manifest.get("sha256"):
            print("WARNING: Backup SHA-256 does not match manifest", file=sys.stderr)

    dst = config.DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    shutil.copy2(in_path, dst)
    print(f"Restored {in_path} -> {dst}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="agentos.backup", description="AgentOS backup/restore")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", action="store_true", help="Create a backup")
    group.add_argument("--restore", action="store_true", help="Restore a backup")
    parser.add_argument("--out", help="Output path for backup")
    parser.add_argument("--in", dest="in_path", help="Input backup path for restore")
    args = parser.parse_args(argv)

    if args.backup:
        out = args.out or f"data/agentos-backup-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.db"
        backup(out)
    elif args.restore:
        restore(args.in_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
