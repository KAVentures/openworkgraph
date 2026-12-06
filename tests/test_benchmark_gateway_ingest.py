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
