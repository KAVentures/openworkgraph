"""A damaged local database stops startup with a way forward, never a rewrite.

The evidence store is never repaired or replaced automatically. Startup says
which file is damaged, that it was left unchanged, which backup is newest,
and how to restore offline.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
from server.db import LocalDatabaseDamaged, init_db
try:
    init_db()
except LocalDatabaseDamaged as exc:
    print("DAMAGED", exc)
    raise SystemExit(3)
print("OPENED")
"""


def _start(tmp_path: Path, *, backups: Path | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    if backups is not None:
        env["OWG_BACKUP_DIR"] = str(backups)
    return subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, env=env, text=True,
                          capture_output=True, timeout=120)


def test_a_damaged_database_is_named_left_unchanged_and_points_to_the_newest_backup(tmp_path):
    database = tmp_path / "data" / "workflow_observer.db"
    database.parent.mkdir(parents=True)
    damaged = b"not an SQLite database " * 2000
    database.write_bytes(damaged)
    backups = tmp_path / "owg-backups"
    backups.mkdir()
    for name in ("owg-backup-20261201-090000.zip", "owg-backup-20261215-090000.zip"):
        (backups / name).write_bytes(b"zip")

    result = _start(tmp_path, backups=backups)
    assert result.returncode == 3, result.stderr
    message = result.stdout
    assert "SQLITE_NOTADB" in message and str(database) in message and "left unchanged" in message
    assert "owg-backup-20261215-090000.zip" in message
    assert "python -m server.local_backup plan" in message and "restore <backup.zip> --replace" in message
    assert database.read_bytes() == damaged
    assert sorted(p.name for p in database.parent.iterdir()) == ["workflow_observer.db"]


def test_a_malformed_database_without_backups_says_none_were_found(tmp_path):
    database = tmp_path / "data" / "workflow_observer.db"
    database.parent.mkdir(parents=True)
    conn = sqlite3.connect(database)
    conn.execute("CREATE TABLE filler (value TEXT)")
    conn.executemany("INSERT INTO filler VALUES (?)", [("x" * 500,) for _ in range(400)])
    conn.commit()
    conn.close()
    data = bytearray(database.read_bytes())
    data[100:4096] = b"\xab" * (4096 - 100)  # the schema page
    database.write_bytes(bytes(data))
    before = database.read_bytes()

    result = _start(tmp_path, backups=tmp_path / "missing-backups")
    assert result.returncode == 3, result.stderr
    assert "SQLITE_CORRUPT" in result.stdout or "SQLITE_NOTADB" in result.stdout
    assert "No backups were found" in result.stdout
    assert database.read_bytes() == before


def test_a_healthy_database_still_opens(tmp_path):
    result = _start(tmp_path)
    assert result.returncode == 0 and "OPENED" in result.stdout, result.stderr
