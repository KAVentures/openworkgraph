"""Measured scale run for the native Salesforce field-history feed (#1572). Synthetic; no live provider.

    python scripts/benchmark_salesforce_feed.py [history_rows_per_object_per_window=200] [windows=3]

Reuses the connector's own test fixtures (fake OAuth grant and an in-process HTTP transport) and runs the real
ingestion path for all five history objects over advancing 24 h windows with a 60 min overlap. Rows sit on one
fixed timeline per object, so overlap re-serves the same history IDs. Reports JSON like the REST and SQL
benchmarks. Numbers describe this machine only; Salesforce API latency and limits are not measured.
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str]) -> int:
    per_object = int(argv[0]) if argv else 200
    windows = int(argv[1]) if len(argv) > 1 else 3
    if not (1 <= per_object <= 200 and 1 <= windows <= 7):
        raise SystemExit("history_rows_per_object_per_window 1..200 (one provider page), windows 1..7")
    with tempfile.TemporaryDirectory(prefix="owg-sf-bench-") as directory:
        os.environ.update(WORKFLOW_OBSERVER_DATA=directory, WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"))
        import httpx
        from server import connector_oauth as oauth
        from server import enterprise_rest_feed as rest
        from server import event_log_workspace as workspace
        from server import local_scheduler as scheduler
        from server import salesforce_history_feed as sf
        from tests import test_salesforce_history_feed as fx
        workspace.DATA_DIR = Path(directory)
        scheduler.DATA_DIR = Path(directory)
        grants = [{"connection_id": fx.CONNECTION, "provider": "salesforce", "host": fx.HOST,
                   "scopes": ["api", "refresh_token", "id"], "has_refresh_token": True,
                   "reauthorization_required": False}]
        oauth.status = lambda: {"connections": grants}
        oauth.api_host = lambda _: fx.HOST
        oauth.bearer_for = lambda *_: fx.TOKEN
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        p = sf.create({**fx.config(), "initial_since": rest._iso(since)})
        step = timedelta(hours=24) / per_object
        objects = list(sf.OBJECTS)

        def handler(request):
            obj = fx.object_from(request)
            soql = request.url.params["q"]
            lower = rest._stamp(soql.split("CreatedDate >= ", 1)[1].split(" ", 1)[0])
            upper = rest._stamp(soql.split("CreatedDate < ", 1)[1].split(" ", 1)[0])
            rows, i = [], max(0, int((lower - since) / step) - 1)
            while since + i * step < upper:
                at = since + i * step
                if at >= lower:
                    n = objects.index(obj) * 10_000_000 + i + 1
                    rows.append({**fx.item(p, obj, n, at=at), "Id": "017" + f"{n:012d}"})
                i += 1
            return fx.page(rows)

        timings, added = [], 0
        for _ in range(windows):
            current = rest.inventory()["profiles"][0]
            started = time.perf_counter()
            result = rest.run(current["profile_id"], current["revision"], confirm_reads=True, confirm_retention=True,
                              client_factory=fx.factory(fx.route(handler)))
            timings.append(time.perf_counter() - started)
            added += result["events_added"]
        retained = workspace.list_logs()["logs"][0]["events"]
        total = sum(timings)
        expected = per_object * len(objects) * windows
        report = {
            "benchmark": "salesforce_history_feed_scale", "synthetic": True, "live_provider": False,
            "settings": {"history_rows_per_object_per_window": per_object, "objects": len(objects), "windows": windows},
            "events_added": added, "events_retained": retained,
            "checks": {"every_added_event_retained_once": retained == added,
                       "every_history_row_ingested_once": added == expected},
            "wall_seconds_total": round(total, 3), "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(added / total, 1) if total else None,
            "peak_rss_mb": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
                                 / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
            "not_measured": ["Salesforce API latency, limits and paging beyond one page per object", "network"],
        }
        print(json.dumps(report, indent=2))
        return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
