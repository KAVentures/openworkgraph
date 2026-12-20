"""Reference snapshots intersect authorization before the retrieval budget."""
from datetime import datetime, timedelta, timezone
from random import Random
import json
import sqlite3

import pytest

from server.recent_resource_references import reference_tail

BASE = datetime(2026, 10, 14, 10, tzinfo=timezone.utc)


def timestamp(us, offset=0):
    return (BASE + timedelta(microseconds=us)).astimezone(timezone(timedelta(minutes=offset))).isoformat()


def database(records):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    conn.executemany("INSERT INTO events(event_id, observed_at, metadata_json) VALUES(?,?,?)", [
        (str(i), at, json.dumps({"resource_reference": {"resource_ref": "owg:r:" + f"{i:032x}"}}))
        for i, at in records
    ])
    return conn


def test_snapshot_is_inclusive_and_applied_before_scan_budget():
    records = [(0, timestamp(-1)), (1, timestamp(0, 60))]
    records.extend((i, timestamp(i)) for i in range(2, 500))
    with database(records) as conn:
        result = reference_tail(conn, lease={"mode": "all_saved"}, snapshot_at=timestamp(0), limit=2)
    assert {row["event_id"] for row in result["recent_evidence"]} == {"0", "1"}
    assert result["reference_rows_examined"] == 2
    assert result["reference_rows_unexamined"] is False
    assert result["reference_snapshot_at"] == timestamp(0).replace("+00:00", ".000000+00:00")
    assert result["reference_snapshot_is_transactional"] is False


def test_snapshot_cannot_expand_selected_range_or_current_grant():
    records = [(i, timestamp(us)) for i, us in enumerate((-101, -100, -1, 0, 20, 40, 50, 60))]
    with database(records) as conn:
        result = reference_tail(conn, lease={"mode": "selected_range", "since": timestamp(-100),
                                            "until": timestamp(0)}, run_started_at=timestamp(40),
                                snapshot_at=timestamp(50))
    assert {row["event_id"] for row in result["recent_evidence"]} == {"1", "2", "5", "6"}


@pytest.mark.parametrize("snapshot", ["", "invalid", "2026-10-14T10:00:00", 42, {}])
def test_bad_snapshot_never_falls_back_to_unbounded_read(snapshot):
    with database([(1, timestamp(0))]) as conn:
        with pytest.raises(ValueError, match="timezone-aware"):
            reference_tail(conn, lease={"mode": "all_saved"}, snapshot_at=snapshot)


def test_no_grant_returns_no_rows_even_with_snapshot():
    with database([(1, timestamp(0))]) as conn:
        result = reference_tail(conn, lease={"mode": "off"}, snapshot_at=timestamp(1))
    assert result["recent_evidence"] == []
    assert result["reference_rows_examined"] == 0


def test_randomized_grant_snapshot_intersection_matches_datetime_oracle():
    rng = Random(1794)
    for _ in range(100):
        records = [(i, rng.randrange(-2000, 2000)) for i in range(80)]
        lo, hi = sorted(rng.sample(range(-2000, 2000), 2))
        current = rng.randrange(-2000, 2000)
        snapshot = rng.randrange(-2000, 2000)
        with database([(i, timestamp(us, rng.choice((-300, 0, 60, 330)))) for i, us in records]) as conn:
            result = reference_tail(conn, lease={"mode": "selected_range", "since": timestamp(lo),
                                                "until": timestamp(hi)}, run_started_at=timestamp(current),
                                    snapshot_at=timestamp(snapshot), limit=100)
        expected = {str(i) for i, us in records if (lo <= us < hi or us >= current) and us <= snapshot}
        assert {row["event_id"] for row in result["recent_evidence"]} == expected
        assert result["reference_rows_examined"] == len(expected)
        assert not result["reference_rows_unexamined"]
