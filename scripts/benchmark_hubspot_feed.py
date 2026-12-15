"""Measured scale run for the native HubSpot property-history feed (#1572). Synthetic; no live provider.

    python scripts/benchmark_hubspot_feed.py [records_per_object=100] [versions_per_record_per_window=10] [windows=3]

Reuses the connector's test catalog and token fixture and runs the real batch-read ingestion path for all four CRM
objects over advancing 24 h windows (60 min overlap). Each selected record returns its full ``status`` history on
one fixed timeline, as HubSpot does, so the connector must drop versions outside the window and deduplicate the
overlap itself. Reports JSON like the other connector benchmarks. HubSpot API latency and limits are not measured.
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
    records = int(argv[0]) if argv else 100
    versions = int(argv[1]) if len(argv) > 1 else 10
    windows = int(argv[2]) if len(argv) > 2 else 3
    if not (1 <= records <= 100 and 1 <= versions <= 50 and 1 <= windows <= 5):
        raise SystemExit("records_per_object 1..100, versions_per_record_per_window 1..50, windows 1..5")
    with tempfile.TemporaryDirectory(prefix="owg-hs-bench-") as directory:
        os.environ.update(WORKFLOW_OBSERVER_DATA=directory, WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"))
        import httpx
        from server import enterprise_rest_feed as rest
        from server import event_log_workspace as ws
        from server import hubspot_history_feed as hs
        from server import local_scheduler as scheduler
        from tests import test_hubspot_history_feed as fx
        ws.DATA_DIR = Path(directory)
        scheduler.DATA_DIR = Path(directory)
        os.environ[fx.ENV] = fx.TOKEN
        os.environ[hs.CATALOG] = json.dumps({"primary": {"hub_id": 1001, "app_id": 2001, "credential_env": fx.ENV,
                                                         "scopes": fx.SCOPES}})
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        selections = [{"object_type": obj, "record_ids": [str(1000 * (k + 1) + i) for i in range(records)],
                       "properties": ["status"]} for k, obj in enumerate(hs.OBJECTS)]
        p = hs.create({**fx.config(), "initial_since": rest._iso(since), "selections": selections, "batch_size": 50,
                       "include_created": False})
        step = timedelta(hours=24) / versions
        horizon = since + timedelta(days=windows + 1)

        def history(rid: str):
            offset = (int(rid) % 997) * timedelta(seconds=1)  # distinct times per record
            out, i = [], 0
            while since + i * step + offset < horizon:
                at = rest._iso(since + i * step + offset)
                out.append({"timestamp": at, "value": f"v{i}", "sourceId": "bench", "sourceLabel": "bench"})
                i += 1
            return out[::-1]

        def handle(req):
            body = json.loads(req.content)
            if req.url.path == hs.IDENTITY:
                return httpx.Response(200, json={"hubId": 1001, "appId": 2001, "scopes": fx.SCOPES})
            first = rest._iso(since)
            rows = [{"id": r["id"], "archived": False, "createdAt": first, "updatedAt": first,
                     "properties": {"hs_object_id": r["id"]}, "propertiesWithHistory": {"status": history(r["id"])}}
                    for r in body["inputs"]]
            return httpx.Response(200, json={"status": "COMPLETE", "results": rows})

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
        total = sum(timings)
        expected = records * len(hs.OBJECTS) * versions * windows
        report = {
            "benchmark": "hubspot_history_feed_scale", "synthetic": True, "live_provider": False,
            "settings": {"records_per_object": records, "objects": len(hs.OBJECTS),
                         "versions_per_record_per_window": versions, "windows": windows},
            "events_added": added, "events_retained": retained,
            "checks": {"every_added_event_retained_once": retained == added,
                       "every_in_window_version_ingested_once": added == expected},
            "expected_events": expected,
            "wall_seconds_total": round(total, 3), "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(added / total, 1) if total else None,
            "peak_rss_mb": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
                                 / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
            "not_measured": ["HubSpot API latency and rate limits", "network"],
        }
        print(json.dumps(report, indent=2))
        return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
