"""Opt-in local aggregate counts; no captured work data or automatic upload."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from .module_registry import DASHBOARD_MODULE_KEYS, MODULE_KEYS

ENV = "OWG_MODULE_USAGE_DB"
# Stable SQLite application ID; do not modify an existing unrelated database.
_APPLICATION_ID = 0x4F574755
_MAX_COUNT = 2**63 - 1
# Exact first-party compact tool identifiers, never user-provided labels.
MCP_TOOLS = frozenset({
    "get_current_work_context", "get_context_pulse", "list_history", "search_work",
    "get_workflow_trace", "get_work_profile", "find_repeated_workflows",
    "get_workflow_evidence", "get_workflow_knowledge", "save_workflow_knowledge",
    "forget_workflow_knowledge", "get_task_context", "how_did_similar_runs_go",
    "get_agent_runs", "get_agent_handoff", "get_playbooks",
    "get_automation_capabilities", "read_evidence_file",
    "get_goal_context", "get_record_graph", "get_opted_in_work_text",
})
_SCHEMA = (
    "CREATE TABLE module_usage (module TEXT PRIMARY KEY NOT NULL, "
    "requests INTEGER NOT NULL CHECK(requests >= 0))",
    "CREATE TABLE mcp_usage (tool TEXT PRIMARY KEY NOT NULL, "
    "requests INTEGER NOT NULL CHECK(requests >= 0))",
    "CREATE TABLE dashboard_usage (module TEXT PRIMARY KEY NOT NULL, "
    "requests INTEGER NOT NULL CHECK(requests >= 0))",
)
_V2_TABLES = {("table", "module_usage"), ("table", "mcp_usage")}
_V3_TABLES = _V2_TABLES | {("table", "dashboard_usage")}


def configured_db() -> Path | None:
    value = os.environ.get(ENV)
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else None


def _private_regular_file(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    info = path.stat()
    return info.st_nlink == 1 and (os.name != "posix" or info.st_mode & 0o077 == 0)


def _check_database(conn: sqlite3.Connection, *, migrate: bool = False) -> bool:
    if conn.execute("PRAGMA application_id").fetchone()[0] != _APPLICATION_ID:
        raise ValueError("not a dedicated OWG usage database")
    # Refuse unrelated tables/triggers/views, even if an application ID was copied.
    actual = set(conn.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
    if actual == _V2_TABLES:
        if migrate:
            conn.execute(_SCHEMA[2])
            return True
        return False
    if actual != _V3_TABLES:
        raise ValueError("unexpected usage database schema")
    return True


def _record(kind: str, key: object, db: Path | None) -> bool:
    allowed = {"module": MODULE_KEYS, "mcp": MCP_TOOLS,
               "dashboard": DASHBOARD_MODULE_KEYS}[kind]
    if type(key) is not str or key not in allowed:
        return False
    path = db if db is not None else configured_db()
    if path is None or not path.is_absolute():
        return False
    try:
        # Exclusive creation; existing arbitrary SQLite files are never migrated.
        # The operator must choose a private directory and a fresh filename.
        created = False
        if not path.exists() and not path.is_symlink():
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
                created = True
        if not _private_regular_file(path):
            return False
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=0.1)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                if created:
                    for statement in _SCHEMA:
                        conn.execute(statement)
                    conn.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
                _check_database(conn, migrate=True)
                # SQL identifiers are constants, not input.
                table, column = {
                    "module": ("module_usage", "module"),
                    "mcp": ("mcp_usage", "tool"),
                    "dashboard": ("dashboard_usage", "module"),
                }[kind]
                conn.execute(
                    f"INSERT INTO {table}({column}, requests) VALUES (?, 1) "
                    f"ON CONFLICT({column}) DO UPDATE SET requests = "
                    "CASE WHEN requests < ? THEN requests + 1 ELSE requests END",
                    (key, _MAX_COUNT),
                )
        return True
    except (OSError, sqlite3.Error, ValueError):
        return False


def record_success(module: str, *, db: Path | None = None) -> bool:
    """Best-effort successful registered local API response counter."""
    return _record("module", module, db)


def record_mcp_success(tool: object, *, db: Path | None = None) -> bool:
    """Best-effort allowlisted successful local MCP audit-report counter."""
    return _record("mcp", tool, db)


def record_dashboard_interaction(module: object, *, db: Path | None = None) -> bool:
    """Best-effort report of a first explicit module interaction on a dashboard page."""
    return _record("dashboard", module, db)


def snapshot(path: Path) -> dict:
    if not _private_regular_file(path):
        raise ValueError("an existing private local counter file is required")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        has_dashboard = _check_database(conn)
        counts = {
            key: value
            for key, value in conn.execute("SELECT module, requests FROM module_usage ORDER BY module")
            if key in MODULE_KEYS and type(value) is int and value >= 0
        }
        mcp_counts = {
            key: value
            for key, value in conn.execute("SELECT tool, requests FROM mcp_usage ORDER BY tool")
            if key in MCP_TOOLS and type(value) is int and value >= 0
        }
        dashboard_counts = {
            key: value
            for key, value in conn.execute("SELECT module, requests FROM dashboard_usage ORDER BY module")
            if key in DASHBOARD_MODULE_KEYS and type(value) is int and value >= 0
        } if has_dashboard else {}
    return {"schema": "owg.module-usage.v3",
            "metric": "successful_local_api_requests", "counts": counts,
            "reported_successful_mcp_calls": mcp_counts,
            "reported_dashboard_interactions": dashboard_counts}


def main() -> None:
    parser = argparse.ArgumentParser(description="Review local OWG module counters (no upload)")
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(snapshot(args.db), sort_keys=True))


if __name__ == "__main__":
    main()
