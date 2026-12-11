"""Explicitly opt-in, local aggregate module usage counters.

No event payloads, timestamps, paths, query strings, account or device IDs,
prompts, IP addresses, or network transport. Counts measure successful local
API requests, not unique humans, tab opens, or successful business outcomes.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sqlite3

from .module_registry import MODULE_KEYS

ENV = "OWG_MODULE_USAGE_DB"
_SCHEMA = """CREATE TABLE IF NOT EXISTS module_usage (
    module TEXT PRIMARY KEY NOT NULL,
    requests INTEGER NOT NULL CHECK(requests >= 0)
)"""
_MAX_COUNT = 2**63 - 1


def configured_db() -> Path | None:
    value = os.environ.get(ENV)
    if not value:
        return None
    path = Path(value)
    # Require an explicit, absolute local destination; never use the evidence
    # database or infer a destination from current work context.
    return path if path.is_absolute() else None


def record_success(module: str, *, db: Path | None = None) -> bool:
    """Best-effort counter; failure must not change a business response."""
    if module not in MODULE_KEYS:
        return False
    path = db if db is not None else configured_db()
    if path is None or not path.is_absolute():
        return False
    try:
        # A new database is private by default on POSIX. Do not follow an
        # existing symbolic link or create missing directories.
        if path.is_symlink():
            return False
        if not path.exists():
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        if path.is_symlink() or not path.is_file():
            return False
        with sqlite3.connect(path, timeout=0.1) as conn:
            conn.execute(_SCHEMA)
            conn.execute(
                """INSERT INTO module_usage(module, requests) VALUES (?, 1)
                   ON CONFLICT(module) DO UPDATE SET requests =
                   CASE WHEN requests < ? THEN requests + 1 ELSE requests END""",
                (module, _MAX_COUNT),
            )
        return True
    except (OSError, sqlite3.Error):
        return False


def snapshot(path: Path) -> dict:
    """Read an existing counter file for deliberate local review/export."""
    if not path.is_file() or path.is_symlink():
        raise ValueError("an existing local counter file is required")
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        counts = {
            key: value
            for key, value in conn.execute("SELECT module, requests FROM module_usage ORDER BY module")
            if key in MODULE_KEYS and type(value) is int and value >= 0
        }
    return {"schema": "owg.module-usage.v1",
            "metric": "successful_local_api_requests", "counts": counts}


def main() -> None:
    parser = argparse.ArgumentParser(description="Review local OWG module counters (no upload)")
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.db), sort_keys=True))


if __name__ == "__main__":
    main()
