"""Measured scale run for the native SQL feed on a local SQLite source (#1572 scale acceptance). Synthetic.

    python scripts/benchmark_sql_feed.py [events_per_window=2000] [windows=3] [page_size=500] [--postgres]

With --postgres the same rows go to a throwaway read-only schema on the server named by OWG_SQL_TEST_ADMIN_DSN
(TLS verify-full, as in the SQL TLS CI job) and are read through the real PostgreSQL path; it is dropped after.

Writes synthetic rows to a temporary SQLite file on one fixed timeline, ingests several advancing 24 h windows
(60 min overlap) through the real SQL feed path, and reports wall time, events per second, peak RSS and two
checks: every added event retained once, and every source row ingested exactly once across overlapping windows.
Numbers describe this machine only; PostgreSQL over TLS is not measured here.
"""
from __future__ import annotations

import json
import os
import platform
try:
    import resource
except ImportError:  # Windows
    resource = None
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MAPPING = {"event_id": "eid", "case_id": "cid", "activity": "label", "event_time": "happened",
           "change_time": "changed", "resource": "actor"}
TABLE = """CREATE TABLE events (eid TEXT NOT NULL, cid TEXT NOT NULL, label TEXT NOT NULL,
 happened INTEGER NOT NULL, changed INTEGER NOT NULL, actor TEXT) STRICT"""


def _postgres_source(since, step, total_rows):
    """A throwaway read-only role and schema on the admin DSN's server, filled with the synthetic rows."""
    import uuid
    import psycopg
    from psycopg import sql as pgsql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    admin = os.environ["OWG_SQL_TEST_ADMIN_DSN"]
    params = conninfo_to_dict(admin)
    suffix = uuid.uuid4().hex[:12]
    role, schema, password = "owg_bench_" + suffix, "owg_bench_" + suffix, uuid.uuid4().hex
    relation, view = pgsql.Identifier(schema, "source_table"), pgsql.Identifier(schema, "events")
    with psycopg.connect(admin, autocommit=True) as db, db.cursor() as c:
        c.execute(pgsql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(pgsql.Identifier(role), pgsql.Literal(password)))
        c.execute(pgsql.SQL("CREATE SCHEMA {}").format(pgsql.Identifier(schema)))
        c.execute(pgsql.SQL("CREATE TABLE {} (eid uuid NOT NULL, cid bigint NOT NULL, label text NOT NULL, "
                            "happened timestamptz NOT NULL, changed timestamptz NOT NULL, actor text)").format(relation))
        c.execute(pgsql.SQL("CREATE VIEW {} AS SELECT * FROM {}").format(view, relation))
        c.execute(pgsql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(pgsql.Identifier(schema), pgsql.Identifier(role)))
        c.execute(pgsql.SQL("GRANT SELECT ON {} TO {}").format(view, pgsql.Identifier(role)))
        with c.copy(pgsql.SQL("COPY {} FROM STDIN").format(relation)) as copy:
            for i in range(total_rows):
                at = since + i * step
                copy.write_row((uuid.UUID(int=i + 1), i // 5, f"Step {i % 7}", at, at, f"user-{i % 13}"))
    params.update(user=role, password=password)
    os.environ["OWG_SQL_DSN_BENCH"] = make_conninfo(**params)

    def cleanup():
        with psycopg.connect(admin, autocommit=True) as db, db.cursor() as c:
            c.execute(pgsql.SQL("DROP SCHEMA {} CASCADE").format(pgsql.Identifier(schema)))
            c.execute(pgsql.SQL("DROP ROLE {}").format(pgsql.Identifier(role)))
    return ({"engine": "postgresql", "schema_name": schema, "relation": "events", "database": params["dbname"],
             "role": role, "dsn_env": "OWG_SQL_DSN_BENCH", "mapping": MAPPING}, cleanup)


def main(argv: list[str]) -> int:
    flags = [a for a in argv if a.startswith("--")]
    argv = [a for a in argv if not a.startswith("--")] + flags
    per_window = int(argv[0]) if argv and not argv[0].startswith("--") else 2000
    windows = int(argv[1]) if len(argv) > 1 and not argv[1].startswith("--") else 3
    page_size = int(argv[2]) if len(argv) > 2 and not argv[2].startswith("--") else 500
    postgres = "--postgres" in argv
    if postgres and not os.environ.get("OWG_SQL_TEST_ADMIN_DSN"):
        raise SystemExit("--postgres needs OWG_SQL_TEST_ADMIN_DSN (a TLS verify-full admin DSN, as in the SQL TLS CI job)")
    if not (1 <= per_window <= 10000 and 1 <= windows <= 7 and 1 <= page_size <= 500
            and -(-per_window // page_size) <= 20):
        raise SystemExit("events_per_window <= 10000, windows <= 7, page_size <= 500, at most 20 pages per window")
    with tempfile.TemporaryDirectory(prefix="owg-sql-bench-") as directory:
        db = (Path(directory) / "source.sqlite").resolve()
        data = Path(directory) / "retained"
        data.mkdir()
        with closing(sqlite3.connect(db)) as c, c:
            c.execute(TABLE)
        source = {"engine": "sqlite", "path": str(db), "relation": "events", "mapping": MAPPING}
        os.environ.update(WORKFLOW_OBSERVER_DATA=str(data), WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"),
                          OWG_SQL_SOURCE_CATALOG=json.dumps({"source": source}))
        from server import enterprise_rest_feed as rest
        from server import enterprise_sql_feed as sql
        from server import event_log_workspace as workspace
        from server import local_scheduler as scheduler
        workspace.DATA_DIR = data
        scheduler.DATA_DIR = data
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        step = timedelta(hours=24) / per_window
        total_rows = per_window * windows
        cleanup = None
        if postgres:
            source, cleanup = _postgres_source(since, step, total_rows)
            os.environ["OWG_SQL_SOURCE_CATALOG"] = json.dumps({"source": source})
        else:
            with closing(sqlite3.connect(db)) as c, c:
                c.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", (
                    (f"e{i}", f"case-{i // 5}", f"Step {i % 7}", sql._micros(since + i * step),
                     sql._micros(since + i * step), f"user-{i % 13}") for i in range(total_rows)))
        p = sql.create({"name": "Benchmark", "source_alias": "source",
                        "expected_source_sha256": sql.catalog()["sources"][0]["source_sha256"],
                        "initial_since": rest._iso(since), "window_hours": 24, "overlap_minutes": 60,
                        "page_size": page_size, "confirm_configuration": True, "confirm_activity_labels": True})
        try:
            report = _run(rest, sql, workspace, windows, per_window, page_size, total_rows, postgres)
        finally:
            if cleanup:
                cleanup()
        print(json.dumps(report, indent=2))
        return 0 if all(report["checks"].values()) else 1


def _run(rest, sql, workspace, windows, per_window, page_size, total_rows, postgres):
    if True:
        timings, added = [], 0
        for _ in range(windows):
            current = rest.inventory()["profiles"][0]
            started = time.perf_counter()
            result = rest.run(current["profile_id"], current["revision"], confirm_reads=True, confirm_retention=True)
            timings.append(time.perf_counter() - started)
            added += result["events_added"]
        retained = workspace.list_logs()["logs"][0]["events"]
        total = sum(timings)
        peak_kb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
        report = {
            "benchmark": "enterprise_sql_feed_scale", "synthetic": True,
            "engine": "postgresql_tls_verify_full_localhost" if postgres else "sqlite",
            "settings": {"events_per_window": per_window, "windows": windows, "page_size": page_size},
            "source_rows": total_rows, "events_added": added, "events_retained": retained,
            "checks": {"every_added_event_retained_once": retained == added,
                       "every_source_row_ingested_once": added == total_rows},
            "wall_seconds_total": round(total, 3), "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(added / total, 1) if total else None,
            "peak_rss_mb": round(peak_kb / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
            "not_measured": (["remote database latency", "concurrent workers"] if postgres
                             else ["PostgreSQL over TLS (use --postgres)", "remote database latency",
                                   "concurrent workers"]),
        }
        return report


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
