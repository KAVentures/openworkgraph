import os

import pytest

from scripts.benchmark_gateway_ingest import main


def test_gateway_ingest_benchmark_checks_hold_on_sqlite():
    report = main(["3", "250", "100"])
    assert report["events_expected"] == report["stored_events"] == 750
    assert all(report["checks"].values()), report["checks"]


@pytest.mark.skipif(not os.environ.get("OWG_BENCH_GATEWAY_POSTGRES_URL"), reason="no PostgreSQL URL")
def test_gateway_ingest_benchmark_checks_hold_on_postgres():
    report = main(["3", "250", "100", "--postgres", os.environ["OWG_BENCH_GATEWAY_POSTGRES_URL"]])
    assert all(report["checks"].values()), report["checks"]


def test_peak_rss_unavailable_without_posix_resource(monkeypatch):
    from scripts import benchmark_gateway_ingest as benchmark

    monkeypatch.setattr(benchmark, "resource", None)
    assert benchmark._peak_rss_mb() is None


@pytest.mark.parametrize(("platform", "raw"), [("linux", 2048), ("darwin", 2097152)])
def test_peak_rss_uses_platform_units(monkeypatch, platform, raw):
    from types import SimpleNamespace
    from scripts import benchmark_gateway_ingest as benchmark

    monkeypatch.setattr(benchmark, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=raw)))
    monkeypatch.setattr(benchmark, "sys", SimpleNamespace(platform=platform))
    assert benchmark._peak_rss_mb() == 2.0
