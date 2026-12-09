"""Exact proposal observation-window checks independent of SQLite rounding."""
import sqlite3

import pytest

from shared import evidence_deletion
from shared.local_proposal_source import require_clean_proposal_source


@pytest.fixture(autouse=True)
def empty_registry(monkeypatch):
    monkeypatch.setattr(evidence_deletion, "read_state", lambda: {"intervals": []})


SINCE = "2026-01-01T10:00:00.000400Z"
UNTIL = "2026-01-01T11:00:00.000400Z"


@pytest.mark.parametrize("observed", [
    "2026-01-01T10:00:00.000399Z",
    "2026-01-01T11:00:00.000400Z",
    "2026-01-01T11:00:00.000401Z",
    "2026-01-01T12:00:00.000400+01:00",
    "2026-01-01T10:00:00.000400",
    "bad", None,
])
def test_outside_or_unclassifiable_observation_refuses_entire_source(observed):
    rows = [{"observed_at": SINCE}, {"observed_at": observed, "window_title": "private fixture"}]
    with pytest.raises(ValueError, match="inside the authorized window") as error:
        require_clean_proposal_source(rows, since=SINCE, until=UNTIL)
    assert "private fixture" not in str(error.value)
    assert rows[1]["observed_at"] == observed


@pytest.mark.parametrize("observed", [
    SINCE, "2026-01-01T10:00:00.000401Z", "2026-01-01T11:00:00.000399Z",
    "2026-01-01T11:00:00.000400+01:00", "2026-01-01T05:30:00.000400-04:30",
])
def test_inclusive_start_exclusive_end_and_offsets(observed):
    require_clean_proposal_source([{"observed_at": observed}], since=SINCE, until=UNTIL)


def test_real_sqlite_rounding_does_not_authorize_earlier_observation():
    earlier = "2026-01-01T10:00:00.000100Z"
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE events (observed_at TEXT)")
        db.execute("INSERT INTO events VALUES (?)", (earlier,))
        rows = db.execute("SELECT observed_at FROM events WHERE julianday(observed_at) >= julianday(?)", (SINCE,)).fetchall()
    # SQLite versions may differ in precision. Regardless of the query's
    # rounding behavior, the independent guard must reject the earlier row.
    if rows:
        assert rows == [(earlier,)]
    with pytest.raises(ValueError, match="inside the authorized window"):
        require_clean_proposal_source([{"observed_at": earlier}], since=SINCE)


def test_one_sided_windows():
    require_clean_proposal_source([{"observed_at": SINCE}], since=SINCE)
    require_clean_proposal_source([{"observed_at": SINCE}], until=UNTIL)
    with pytest.raises(ValueError, match="inside the authorized window"):
        require_clean_proposal_source([{"observed_at": UNTIL}], until=UNTIL)


@pytest.mark.parametrize("since,until", [(UNTIL, SINCE), (SINCE, SINCE), ("bad", UNTIL)])
def test_invalid_window_refuses_before_source_iteration(since, until):
    def unexpected_rows():
        pytest.fail("invalid window reached source iteration")
        yield {}

    with pytest.raises(ValueError, match="window is invalid"):
        require_clean_proposal_source(unexpected_rows(), since=since, until=until)
