"""Measure hosted Gateway evidence ingestion and read paging at organization scale.

Usage:
    python scripts/benchmark_gateway_ingest.py [devices] [events_per_device] [batch_size] [--postgres URL]

Simulates many recorder devices, each uploading batches concurrently through the real ``GatewayDB.insert_events``
path, then re-sends every batch (as a recorder does after a lost acknowledgement) and checks nothing is duplicated.
Then pages one person's whole day through ``trace_rows`` and runs a text query, reporting latency. Synthetic
events only; no network or HTTP layer is measured.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import resource
except ImportError:  # Windows has no POSIX resource module.
    resource = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gateway.auth import Principal  # noqa: E402
from gateway.db import GatewayDB  # noqa: E402

ORG = "bench-org"
APPS = ("Outlook", "Chrome", "Excel", "Salesforce", "Teams", "SAP GUI")


def _peak_rss_mb() -> float | None:
    """Return peak resident memory in MiB, or None when unsupported."""
    if resource is None:
        return None
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Darwin reports bytes; Linux and other supported POSIX runners use KiB.
    return round(rss / (1024**2 if sys.platform == "darwin" else 1024), 1)


def _principal(device: int) -> Principal:
    return Principal(f"tok-{device}", "device", ORG, f"person-{device // 2}", f"device-{device}",
                     frozenset({"events:write"}))


def _batches(device: int, events: int, size: int, start: datetime) -> list[list[dict]]:
    rows = []
    for i in range(events):
        app = APPS[(device + i) % len(APPS)]
        rows.append({"event_id": f"d{device}-e{i}", "observed_at": (start + timedelta(seconds=7 * i)).isoformat(),
                     "source": "desktop", "event_type": "app_focus", "app": app,
                     "window_title": f"{app} invoice {i % 97} review", "duration_seconds": 7,
                     "session_id": f"s{device}-{i // 500}", "metadata": {"bench": True, "seq": i}})
    return [rows[i:i + size] for i in range(0, len(rows), size)]


def _upload(db: GatewayDB, device: int, batches: list[list[dict]]) -> tuple[int, int]:
    inserted = acked = 0
    for batch in batches:
        n, ack = db.insert_events(_principal(device), batch)
        inserted += n
        acked += len(ack)
    return inserted, acked


def main(argv: list[str]) -> dict:
    url = None
    if "--postgres" in argv:
        i = argv.index("--postgres")
        url = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    devices = min(int(argv[0]) if argv else 20, 500)
    per_device = min(int(argv[1]) if len(argv) > 1 else 2000, 50_000)
    size = min(int(argv[2]) if len(argv) > 2 else 200, 1000)
    tmp = tempfile.TemporaryDirectory()
    db = GatewayDB(url or f"sqlite:///{Path(tmp.name) / 'gateway.db'}")
    db.init()
    if url:
        with db.connect() as conn:
            db._execute(conn, "DELETE FROM evidence_events WHERE organization_id = ?", (ORG,))
    start = datetime(2026, 11, 2, 8, tzinfo=timezone.utc)
    plan = {d: _batches(d, per_device, size, start) for d in range(devices)}
    expected = devices * per_device
    workers = min(devices, 16)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        first = list(pool.map(lambda d: _upload(db, d, plan[d]), range(devices)))
    ingest = time.perf_counter() - t0
    t1 = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        resend = list(pool.map(lambda d: _upload(db, d, plan[d]), range(devices)))
    resend_seconds = time.perf_counter() - t1

    with db.connect() as conn:
        stored = db._execute(conn, "SELECT COUNT(*) FROM evidence_events WHERE organization_id = ?", (ORG,)).fetchone()[0]

    t2 = time.perf_counter()
    pages = rows_paged = 0
    after_at = after_id = None
    seen: set[str] = set()
    while True:
        page = db.trace_rows(organization_id=ORG, actor_id="person-0", after_at=after_at, after_event_id=after_id,
                             limit=501)
        pages += 1
        body = page[:500]
        rows_paged += len(body)
        seen.update(r["event_id"] for r in body)
        if len(page) <= 500:
            break
        after_at, after_id = body[-1]["observed_at"], body[-1]["event_id"]
    paging = time.perf_counter() - t2
    t3 = time.perf_counter()
    hits = db.trace_rows(organization_id=ORG, query="invoice 42", limit=101)
    query_seconds = time.perf_counter() - t3
    if url:
        with db.connect() as conn:
            db._execute(conn, "DELETE FROM evidence_events WHERE organization_id = ?", (ORG,))
    tmp.cleanup()
    person0 = 2 * per_device if devices > 1 else per_device
    return {
        "backend": "postgresql" if url else "sqlite",
        "devices": devices, "events_per_device": per_device, "batch_size": size, "concurrent_uploaders": workers,
        "events_expected": expected,
        "events_inserted_first_upload": sum(n for n, _ in first),
        "events_acknowledged_first_upload": sum(a for _, a in first),
        "ingest_seconds": round(ingest, 3),
        "ingest_events_per_second": round(expected / ingest, 1),
        "resend_inserted": sum(n for n, _ in resend),
        "resend_seconds": round(resend_seconds, 3),
        "stored_events": stored,
        "one_person_day_pages": pages, "one_person_rows_paged": rows_paged,
        "one_person_paging_seconds": round(paging, 3),
        "text_query_hits": len(hits), "text_query_seconds": round(query_seconds, 3),
        "checks": {
            "every_event_stored_once": stored == expected and sum(n for n, _ in first) == expected,
            "resend_added_nothing": sum(n for n, _ in resend) == 0,
            "paging_complete_without_duplicates": rows_paged == len(seen) == person0,
            "query_found_matches": len(hits) > 0,
        },
        "peak_rss_mb": _peak_rss_mb(),
        "machine": {"python": sys.version.split()[0], "cpus": os.cpu_count()},
        "not_measured": ["HTTP/TLS layer and authentication", "network", "the desktop recorder"],
    }


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1:]), indent=2))
