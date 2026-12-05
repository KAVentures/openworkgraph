"""Measured scale run for the native Slack Enterprise audit-log feed (#1572). Synthetic; no live provider.

    python scripts/benchmark_slack_audit_feed.py [entries_per_day=8000] [windows=3] [entities=500]

Reuses the connector's test token fixture and runs the real audit-log ingestion path (entity-grouped cases) over
advancing 24 h windows with a 60 min overlap. Entries sit on one fixed timeline and are paged with ``cursor``
like the API, filtered by the requested ``oldest``/``latest`` epoch seconds, so the connector must drop boundary
entries and deduplicate the overlap itself. Reports JSON like the other connector benchmarks.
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
    per_day = int(argv[0]) if argv else 8000
    windows = int(argv[1]) if len(argv) > 1 else 3
    entities = int(argv[2]) if len(argv) > 2 else 500
    if not (1 <= per_day <= 9000 and 1 <= windows <= 5 and 1 <= entities <= 5000):
        raise SystemExit("entries_per_day 1..9000 (24 h + overlap must stay under 10,000 rows), windows 1..5")
    with tempfile.TemporaryDirectory(prefix="owg-slack-bench-") as directory:
        os.environ.update(WORKFLOW_OBSERVER_DATA=directory, WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"))
        import httpx
        from server import enterprise_rest_feed as rest
        from server import event_log_workspace as ws
        from server import local_scheduler as scheduler
        from server import slack_native_feed as slack
        from tests import test_slack_native_feed as fx
        ws.DATA_DIR = Path(directory)
        scheduler.DATA_DIR = Path(directory)
        os.environ[fx.ENV] = fx.TOKEN
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        p = slack.create({**fx.config(), "initial_since": rest._iso(since), "page_size": 500})
        step = timedelta(days=1) / per_day
        horizon = since + timedelta(days=windows + 1)
        stamps, i = [], 0
        while since + i * step < horizon:
            stamps.append(slack._epoch_us(since + i * step) // 1_000_000)
            i += 1
        requested: list[tuple[int, int]] = []

        def entry(index: int) -> dict:
            return {"id": f"audit-{index}", "date_create": stamps[index], "action": "file_uploaded",
                    "actor": {"type": "user", "user": {"id": f"U{index % 300:06d}"}},
                    "entity": {"type": "file", "file": {"id": f"F{index % entities:06d}"}},
                    "context": {"location": {"type": "enterprise", "id": fx.ORG}}}

        def handle(req):
            if str(req.url.copy_with(query=None)) == slack.AUTH:
                return fx.auth()
            params = req.url.params
            oldest, latest = int(params["oldest"]), int(params["latest"])
            if "cursor" not in params:
                requested.append((oldest, latest))
            inside = [k for k, s in enumerate(stamps) if oldest <= s <= latest]
            offset = int(params.get("cursor", "0"))
            size = int(params["limit"])
            chunk = inside[offset:offset + size]
            nxt = str(offset + size) if offset + size < len(inside) else ""
            return httpx.Response(200, json={"entries": [entry(k) for k in chunk],
                                             "response_metadata": {"next_cursor": nxt}})

        def factory(**kwargs):
            return httpx.Client(transport=httpx.MockTransport(handle), **kwargs)

        timings, added, windows_read = [], 0, []
        for _ in range(windows):
            current = rest.inventory()["profiles"][0]
            begin = rest._stamp(current["checkpoint"]) if current.get("checkpoint") else since
            started = time.perf_counter()
            result = rest.run(current["profile_id"], current["revision"], confirm_reads=True, confirm_retention=True,
                              client_factory=factory)
            timings.append(time.perf_counter() - started)
            windows_read.append((begin, rest._stamp(result["checkpoint"])))
            added += result["events_added"]
        retained = ws.list_logs()["logs"][0]["events"]
        first = slack._epoch_us(since) / 1_000_000
        last = slack._epoch_us(windows_read[-1][1]) / 1_000_000
        expected = sum(1 for s in stamps if first <= s <= last)  # Slack latest is inclusive
        total = sum(timings)
        report = {
            "benchmark": "slack_audit_feed_scale", "synthetic": True, "live_provider": False,
            "settings": {"entries_per_day": per_day, "windows": windows, "entities": entities,
                         "page_size": 500, "window_hours": 24, "overlap_minutes": 60},
            "events_added": added, "events_retained": retained, "expected_events": expected,
            "checks": {"every_added_event_retained_once": retained == added,
                       "every_entry_up_to_final_checkpoint_ingested_once": added == expected},
            "wall_seconds_total": round(total, 3), "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(added / total, 1) if total else None,
            "peak_rss_mb": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
                                 / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count()},
            "not_measured": ["Slack API latency and tier rate limits", "network"],
        }
        print(json.dumps(report, indent=2))
        return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
