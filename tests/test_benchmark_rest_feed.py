"""The REST feed scale benchmark runs the real ingestion path and checks overlap deduplication (#1572)."""
from __future__ import annotations

import json

import pytest
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("per_window", "page_size"), [(60, 10), (13, 10), (96, 5)])
def test_small_benchmark_retains_every_event_once(per_window, page_size):
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), str(per_window), "2", str(page_size)],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["events_added"] == report["events_retained"] == per_window * 2
    assert all(report["checks"].values()) and report["live_provider"] is False


def test_benchmark_refuses_settings_beyond_feed_limits():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "10001"],
                         capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert out.returncode != 0


@pytest.mark.parametrize(("args", "message"), [
    (["--help"], "usage:"),
    (["--crsh"], "unrecognized arguments: --crsh"),
    (["10", "1", "10", "--crash"], "--crash requires events_per_window greater than page_size"),
    (["--profiles=0"], "--profiles requires"),
    (["97", "2", "5"], "plus the 60-minute overlap"),
    (["97", "1", "5", "--concurrent"], "plus the 60-minute overlap"),
])
def test_benchmark_validates_requested_scenarios_before_running(args, message):
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), *args],
        capture_output=True, text=True, timeout=60, cwd=ROOT,
    )
    if args == ["--help"]:
        assert out.returncode == 0 and message in out.stdout
    else:
        assert out.returncode == 2 and message in out.stderr
        assert not out.stdout


def test_crash_mid_window_keeps_nothing_partial_and_retry_completes():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "60", "2", "10", "--crash"],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    crash = json.loads(out.stdout)["crash_recovery"]
    assert crash["failed_run_error"] and crash["partial_window_retained"] is False
    assert crash["retry_completed_window_without_loss_or_duplicates"] is True


def test_two_simultaneous_runs_ingest_once():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "40", "1", "10",
                          "--concurrent"], capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["concurrency"]["exactly_one_ingested"] is True
    assert report["concurrency"]["outcomes"] == [["ok", 40], ["refused", "rest_run_in_progress"]]
    assert report["events_retained"] == 80


def test_parallel_profiles_all_ingest_their_window():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "30", "1", "10",
                          "--profiles=3"], capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    parallel = json.loads(out.stdout)["parallel_profiles"]
    assert parallel["all_succeeded"] and parallel["events_added"] == 90 and parallel["events_retained_all_logs"] == 120


def test_disabling_a_feed_mid_run_stops_it_without_partial_data():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "50", "1", "10", "--cancel"],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    cancel = json.loads(out.stdout)["cancellation"]
    assert cancel["cancel_request"] == "disabled" and cancel["result"] == "rest_run_invalidated"
    assert cancel["events_retained_by_cancelled_run"] == 0


def test_recovery_concurrency_and_cancellation_can_run_together():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "benchmark_rest_feed.py"), "60", "2", "10",
         "--crash", "--concurrent", "--cancel"],
        capture_output=True, text=True, timeout=120, cwd=ROOT,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    report = json.loads(out.stdout)
    assert report["timed_events_added"] == 120
    assert report["events_added"] == report["events_retained"] == 180
    assert report["crash_recovery"]["retry_completed_window_without_loss_or_duplicates"]
    assert report["concurrency"]["exactly_one_ingested"]
    assert report["cancellation"]["result"] == "rest_run_invalidated"
    assert report["cancellation"]["events_retained_by_cancelled_run"] == 0


def test_sql_feed_benchmark_ingests_every_row_once():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_sql_feed.py"), "60", "2", "10"],
                         capture_output=True, text=True, timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["events_added"] == 120 and all(report["checks"].values())


def test_sql_feed_benchmark_on_real_postgresql_tls():
    import os
    import pytest
    if not os.environ.get("OWG_SQL_TEST_ADMIN_DSN"):
        pytest.skip("needs the TLS PostgreSQL admin DSN used by the SQL TLS CI job")
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_sql_feed.py"), "60", "2", "10",
                          "--postgres"], capture_output=True, text=True, timeout=180, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["engine"].startswith("postgresql") and all(report["checks"].values())


def test_salesforce_benchmark_ingests_every_history_row_once():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_salesforce_feed.py"), "10", "2"],
                         capture_output=True, text=True, timeout=180, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["events_added"] == 100 and all(report["checks"].values())


def test_hubspot_benchmark_ingests_in_window_versions_once():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "benchmark_hubspot_feed.py"), "5", "3", "2"],
                         capture_output=True, text=True, timeout=180, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["events_added"] == report["expected_events"] == 120 and all(report["checks"].values())


@pytest.mark.parametrize("script", ["benchmark_google_audit_feed.py", "benchmark_slack_audit_feed.py"])
def test_native_audit_benchmarks_ingest_each_activity_once(script):
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "150", "2", "20"],
                         capture_output=True, text=True, timeout=180, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["events_added"] == report["expected_events"] > 0 and all(report["checks"].values())
