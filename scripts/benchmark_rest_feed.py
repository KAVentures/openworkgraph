"""Measured scale run for the generic customer REST feed (#1572 scale acceptance). Synthetic, no live provider.

    python scripts/benchmark_rest_feed.py [events_per_window=2000] [windows=3] [page_size=500] [--crash] [--concurrent] [--profiles=N] [--cancel]

Serves synthetic events through an in-process HTTP transport (no network), runs the real ingestion path into a
temporary workspace for several advancing windows, then re-runs the last window's overlap to check deduplication.
Reports wall time, events per second, peak RSS and correctness checks as JSON. Bounded by the feed's own limits
(at most 500 per page, 20 pages and 10,000 rows per window). Numbers describe this machine only.
"""
from __future__ import annotations

import argparse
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

URL = "https://customer.example.com/events"
ENV = "OWG_REST_TOKEN_BENCH"
WINDOW_HOURS = 24
OVERLAP_MINUTES = 60


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Run the synthetic REST feed ingestion benchmark.")
    parser.add_argument("events_per_window", nargs="?", type=int, default=2000)
    parser.add_argument("windows", nargs="?", type=int, default=3)
    parser.add_argument("page_size", nargs="?", type=int, default=500)
    parser.add_argument("--crash", action="store_true", help="fail page two of the final window and retry")
    parser.add_argument("--concurrent", action="store_true", help="race two runs of the same profile")
    parser.add_argument("--cancel", action="store_true", help="disable the profile during a run")
    parser.add_argument("--profiles", type=int, metavar="N", help="run 2–19 additional profiles in parallel")
    args = parser.parse_args(argv)
    per_window, windows, page_size = args.events_per_window, args.windows, args.page_size
    if not (1 <= per_window <= 10000 and 1 <= windows <= 7 and 1 <= page_size <= 500
            and -(-per_window // page_size) <= 20):
        parser.error("events_per_window <= 10000, windows <= 7, page_size <= 500, at most 20 pages per window")
    overlap_rows = per_window * OVERLAP_MINUTES // (WINDOW_HOURS * 60)
    if (windows > 1 or args.concurrent) and per_window + overlap_rows > min(10000, 20 * page_size):
        parser.error("events_per_window plus the 60-minute overlap exceed the feed row or page budget")
    if args.crash and per_window <= page_size:
        parser.error("--crash requires events_per_window greater than page_size")
    if args.profiles is not None and not 2 <= args.profiles <= 19:
        parser.error("--profiles requires 2–19 additional profiles")
    with tempfile.TemporaryDirectory(prefix="owg-rest-bench-") as directory:
        os.environ.update(WORKFLOW_OBSERVER_DATA=directory, WORKFLOW_OBSERVER_AUTH_DIR=str(Path(directory) / "auth"),
                          OWG_REST_ALLOWED_ENDPOINTS=json.dumps([URL]), **{ENV: "synthetic-benchmark-token-123456"})
        import httpx
        from server import enterprise_rest_feed as rest
        from server import event_log_workspace as workspace
        from server import local_scheduler as scheduler
        workspace.DATA_DIR = Path(directory)
        scheduler.DATA_DIR = Path(directory)
        now = rest._now()
        since = (now - timedelta(days=windows + 1)).replace(minute=0, second=0, microsecond=0)
        profile = rest.create({
            "name": "Benchmark", "endpoint": URL, "credential_env": ENV, "initial_since": since.isoformat(),
            "window_hours": WINDOW_HOURS, "overlap_minutes": OVERLAP_MINUTES, "page_size": page_size,
            "mapping": {"event_id": "id", "case_id": "case", "activity": "step", "event_time": "time",
                        "change_time": "changed", "resource": "actor"},
            "confirm_configuration": True, "confirm_activity_labels": True})

        day = timedelta(hours=WINDOW_HOURS)

        def observed_at(index):
            days, position = divmod(index, per_window)
            # Round each offset independently so a day boundary never drifts.
            return since + days * day + (position * day) / per_window

        def records(start, stop):
            # One fixed global timeline: overlapping windows serve the same event IDs, as a real source would.
            i = max(0, ((start - since) * per_window) // day)
            out = []
            while (at := observed_at(i)) < stop:
                if at >= start:
                    out.append({"id": f"e{i}", "case": f"case-{i // 5}", "step": f"Step {i % 7}",
                                "time": rest._iso(at), "changed": rest._iso(at), "actor": f"user-{i % 13}"})
                i += 1
            return out

        failure = {"window": None, "armed": False}

        def handler(request):
            params = request.url.params
            if failure["armed"] and params.get("cursor") is not None:
                failure["armed"] = False
                return httpx.Response(503, json={"error": "synthetic outage after the first page"})
            start, stop = rest._stamp(params["updated_since"]), rest._stamp(params["updated_before"])
            rows = records(start, stop)
            offset = int(params.get("cursor") or 0)
            chunk = rows[offset:offset + page_size]
            nxt = str(offset + page_size) if offset + page_size < len(rows) else None
            return httpx.Response(200, json={"records": chunk, "next_cursor": nxt})

        def factory(**kwargs):
            return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)

        timings, added, recovery = [], 0, None
        for number in range(windows):
            current = rest.inventory()["profiles"][0]
            if args.crash and number == windows - 1:
                # Fail the last window part-way (second page), then run it again as a scheduler retry would.
                failure["armed"] = True
                before = workspace.list_logs()["logs"][0]["events"] if workspace.list_logs()["logs"] else 0
                try:
                    rest.run(current["profile_id"], current["revision"], confirm_reads=True,
                             confirm_retention=True, client_factory=factory)
                    failed = False
                except rest.FeedError as exc:
                    failed = str(exc)
                after = workspace.list_logs()["logs"][0]["events"] if workspace.list_logs()["logs"] else 0
                current = rest.inventory()["profiles"][0]
                recovery = {"failed_run_error": failed, "events_retained_by_failed_run": after - before}
                rest._now = lambda: now + timedelta(hours=1)  # past any failure cooldown, same window
            started = time.perf_counter()
            result = rest.run(current["profile_id"], current["revision"], confirm_reads=True,
                              confirm_retention=True, client_factory=factory)
            timings.append(time.perf_counter() - started)
            added += result["events_added"]
        baseline_added = added
        baseline_retained = workspace.list_logs()["logs"][0]["events"]
        if recovery is not None:
            recovery["partial_window_retained"] = recovery["events_retained_by_failed_run"] > 0
            recovery["retry_completed_window_without_loss_or_duplicates"] = (
                baseline_retained == baseline_added == per_window * windows
            )
        concurrency = None
        if args.concurrent:
            import threading
            rest._now = lambda: now + timedelta(days=1, hours=1)  # one more window is due
            current = rest.inventory()["profiles"][0]
            gate, outcomes = threading.Barrier(2), []
            attempt_finished = threading.Event()

            def contention_factory(**kwargs):
                def hold_lease(request):
                    if not attempt_finished.wait(10):
                        raise TimeoutError("competing benchmark run did not finish")
                    return handler(request)
                return httpx.Client(transport=httpx.MockTransport(hold_lease), **kwargs)

            def attempt():
                gate.wait()
                try:
                    r = rest.run(current["profile_id"], current["revision"], confirm_reads=True,
                                 confirm_retention=True, client_factory=contention_factory)
                    outcomes.append(("ok", r["events_added"]))
                except Exception as exc:  # noqa: BLE001 - recorded, not hidden
                    outcomes.append(("refused", str(exc)[:80]))
                finally:
                    attempt_finished.set()

            threads = [threading.Thread(target=attempt) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            ok = [o for o in outcomes if o[0] == "ok"]
            added += sum(o[1] for o in ok)
            outcomes.sort()
            concurrency = {"simultaneous_runs": 2, "outcomes": outcomes,
                           "exactly_one_ingested": outcomes == [
                               ("ok", per_window), ("refused", "rest_run_in_progress")
                           ]}
        cancellation = None
        if args.cancel:  # disables the profile, so run after contention
            import threading
            rest._now = lambda: now + timedelta(days=2, hours=1)  # another window is due
            current = rest.inventory()["profiles"][0]
            before = workspace.list_logs()["logs"][0]["events"]
            first_page = threading.Event()
            disable_finished = threading.Event()

            def cancel_factory(**kwargs):
                def wait_for_disable(request):
                    first_page.set()
                    if not disable_finished.wait(10):
                        raise TimeoutError("benchmark profile disable did not finish")
                    return handler(request)
                return httpx.Client(transport=httpx.MockTransport(wait_for_disable), **kwargs)

            outcome = {}

            def runner():
                try:
                    rest.run(current["profile_id"], current["revision"], confirm_reads=True,
                             confirm_retention=True, client_factory=cancel_factory)
                    outcome["result"] = "completed"
                except Exception as exc:  # noqa: BLE001 - recorded
                    outcome["result"] = str(exc)[:80]
                outcome["stopped_at"] = time.perf_counter()

            thread = threading.Thread(target=runner)
            thread.start()
            page_requested = first_page.wait(10)
            requested = time.perf_counter()
            try:
                if page_requested:
                    rest.change(current["profile_id"], current["revision"], False)
                    outcome["cancel_request"] = "disabled"
                else:
                    outcome["cancel_request"] = "provider read did not start"
            except Exception as exc:  # noqa: BLE001 - e.g. refused while a run holds the lease
                outcome["cancel_request"] = str(exc)[:80]
            finally:
                disable_finished.set()
            thread.join()
            after = workspace.list_logs()["logs"][0]["events"]
            cancellation = {"method": "disable the profile while a run is reading", **{k: v for k, v in outcome.items()
                            if k != "stopped_at"},
                            "seconds_from_request_to_stop": round(outcome["stopped_at"] - requested, 3),
                            "events_retained_by_cancelled_run": after - before}
        retained = workspace.list_logs()["logs"][0]["events"]  # only the benchmark profile's log exists yet
        parallel = None
        count = args.profiles
        if count is not None:
            import threading
            extra = [rest.create({**profile["config"], "name": f"Parallel {i}", "credential_env": ENV,
                                  "confirm_configuration": True, "confirm_activity_labels": True})
                     for i in range(count)]
            results = []

            def ingest(p):
                try:
                    r = rest.run(p["profile_id"], p["revision"], confirm_reads=True, confirm_retention=True,
                                 client_factory=factory)
                    results.append(r["events_added"])
                except Exception as exc:  # noqa: BLE001 - recorded
                    results.append(str(exc)[:80])

            started = time.perf_counter()
            threads = [threading.Thread(target=ingest, args=(p,)) for p in extra]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            seconds = time.perf_counter() - started
            done = [r for r in results if isinstance(r, int)]
            retained_all = sum(log["events"] for log in workspace.list_logs()["logs"])
            parallel = {"profiles": count, "events_retained_all_logs": retained_all, "succeeded": len(done), "failed": [r for r in results if not isinstance(r, int)],
                        "events_added": sum(done), "wall_seconds": round(seconds, 3),
                        "events_per_second": round(sum(done) / seconds, 1) if seconds else None,
                        "all_succeeded": len(done) == count and all(r == per_window for r in done)}
            parallel["all_succeeded"] = parallel["all_succeeded"] and retained_all >= sum(done) + per_window * windows
        total = sum(timings)
        peak_kb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else 0)
        report = {
            "benchmark": "enterprise_rest_feed_scale",
            "synthetic": True, "live_provider": False,
            "settings": {"events_per_window": per_window, "windows": windows, "page_size": page_size},
            "events_added": added, "events_retained": retained,
            "checks": {"every_added_event_retained_once": retained == added,
                       "no_duplicates_across_overlapping_windows": added == per_window * (windows + bool(concurrency))},
            "crash_recovery": recovery,
            "concurrency": concurrency,
            "cancellation": cancellation,
            "parallel_profiles": parallel,
            "timed_events_added": baseline_added,
            "wall_seconds_total": round(total, 3),
            "wall_seconds_per_window": [round(t, 3) for t in timings],
            "events_per_second": round(baseline_added / total, 1) if total else None,
            "peak_rss_mb": round(peak_kb / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "machine": {"python": platform.python_version(), "platform": platform.platform(),
                        "cpus": os.cpu_count()},
            "not_measured": ["real provider latency or rate limits", "network", "separate worker processes"],
        }
        print(json.dumps(report, indent=2))
        recovery_ok = recovery is None or (
            recovery["failed_run_error"] and recovery["events_retained_by_failed_run"] == 0
            and recovery["retry_completed_window_without_loss_or_duplicates"]
        )
        cancellation_ok = cancellation is None or (
            cancellation["cancel_request"] == "disabled"
            and cancellation["result"] == "rest_run_invalidated"
            and cancellation["events_retained_by_cancelled_run"] == 0
        )
        return 0 if (
            all(report["checks"].values()) and recovery_ok and cancellation_ok
            and (concurrency is None or concurrency["exactly_one_ingested"])
            and (parallel is None or parallel["all_succeeded"])
        ) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
