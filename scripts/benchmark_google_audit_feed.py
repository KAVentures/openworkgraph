"""Measured scale run for the native Google Workspace audit (Reports API) feed (#1572). Synthetic; no live provider.

    python scripts/benchmark_google_audit_feed.py [activities_per_day=8000] [windows=3] [documents=500]

Reuses the connector's test OAuth fixture and runs the real Reports API ingestion path (Drive application,
document-grouped cases) over advancing 24 h windows with a 60 min overlap. Activities sit on one fixed timeline and
are paged with ``pageToken`` exactly like the API, filtered by the requested ``startTime``/``endTime``, so the
connector must deduplicate the overlap itself. Reports JSON like the other connector benchmarks.
"""
from __future__ import annotations

import json
import os
import platform
try:
    import resource
except ImportError:  # Windows
    resource = None
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str]) -> int:
    per_day = int(argv[0]) if argv else 8000
    windows = int(argv[1]) if len(argv) > 1 else 3
    documents = int(argv[2]) if len(argv) > 2 else 500
    if not (1 <= per_day <= 9000 and 1 <= windows <= 5 and 1 <= documents <= 5000):
        raise SystemExit("activities_per_day 1..9000 (24 h + overlap must stay under 10,000 rows), windows 1..5")
    with tempfile.TemporaryDirectory(prefix="owg-google-bench-") as directory:
        os.environ.update(WORKFLOW_OBSERVER_DATA=directory, WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"))
        import httpx
        from server import connector_oauth as oauth
        from server import enterprise_rest_feed as rest
        from server import event_log_workspace as ws
        from server import google_workspace_audit as google
        from server import local_scheduler as scheduler
        from tests import test_google_workspace_audit as fx
        ws.DATA_DIR = Path(directory)
        scheduler.DATA_DIR = Path(directory)
        grants = [{"connection_id": fx.CONNECTION, "provider": "google", "scopes": [google.SCOPE],
                   "has_refresh_token": True, "reauthorization_required": False}]
        oauth.status = lambda: {"connections": grants}
        oauth.bearer_for = lambda connection, provider: fx.TOKEN
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        p = google.create({**fx.config(), "initial_since": rest._iso(since), "page_size": 500})
        step = timedelta(days=1) / per_day
        horizon = since + timedelta(days=windows + 1)
        times, i = [], 0
        while since + i * step < horizon:
            times.append(since + i * step)
            i += 1
        requested: list[tuple] = []

        def activity(index: int) -> dict:
            return {"id": {"time": rest._iso(times[index]), "uniqueQualifier": str(10_000_000 + index),
                           "customerId": fx.CUSTOMER, "applicationName": "drive"},
                    "actor": {"profileId": str(100_000_000_000 + index % 300)},
                    "events": [{"type": "access", "name": "edit",
                                "parameters": [{"name": "doc_id", "value": f"doc-{index % documents}"}]}]}

        def handle(req):
            query = {k: v[0] for k, v in parse_qs(urlsplit(str(req.url)).query).items()}
            start, end = rest._stamp(query["startTime"]), rest._stamp(query["endTime"])
            if "pageToken" not in query:
                requested.append((start, end))
            inside = [k for k, t in enumerate(times) if start <= t < end]
            offset = int(query.get("pageToken", "0"))
            size = int(query["maxResults"])
            chunk = inside[offset:offset + size]
            body = {"kind": "admin#reports#activities", "items": [activity(k) for k in chunk]}
            if offset + size < len(inside):
                body["nextPageToken"] = str(offset + size)
            return httpx.Response(200, json=body)

        def factory(**kwargs):
            return httpx.Client(transport=httpx.MockTransport(handle), **kwargs)

        timings, added = [], 0
        for _ in range(windows):
            current = rest.inventory()["profiles"][0]
            started = time.perf_counter()
            result = rest.run(current["profile_id"], current["revision"], confirm_reads=True, confirm_retention=True,
                              client_factory=factory)
            timings.append(time.perf_counter() - started)
            added += result["events_added"]
        retained = ws.list_logs()["logs"][0]["events"]
        first, last = min(s for s, _ in requested), max(e for _, e in requested)
        expected = sum(1 for t in times if first <= t < last)
        total = sum(timings)
        report = {
            "benchmark": "google_workspace_audit_feed_scale", "synthetic": True, "live_provider": False,
            "settings": {"activities_per_day": per_day, "windows": windows, "documents": documents,
                         "page_size": 500, "window_hours": 24, "overlap_minutes": 60},
            "events_added": added, "events_retained": retained, "expected_events": expected,
            "checks": {"every_added_event_retained_once": retained == added,
                       "every_activity_in_read_windows_ingested_once": added == expected},
            "wall_seconds_total": round(total, 3), "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(added / total, 1) if total else None,
            "peak_rss_mb": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
                                 / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
            "not_measured": ["Google API latency, quotas and report lag", "network", "OAuth token refresh"],
        }
        print(json.dumps(report, indent=2))
        return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
