from __future__ import annotations

import pytest

from shared.time_utils import (
    complete_query_bound,
    normalize_query_bound,
    normalize_timestamp,
)


@pytest.mark.parametrize("value, end, expected", [
    ("2026-12-14", False, "2026-12-14T00:00:00.000000Z"),
    ("2026-12-14", True, "2026-12-14T23:59:59.999999Z"),
    ("20261214", True, "2026-12-14T23:59:59.999999Z"),
    (" 2026-12-14 ", True, "2026-12-14T23:59:59.999999Z"),
    ("2026-12-14T09:30", True, "2026-12-14T09:30:00.000000Z"),
    ("2026-12-14T09:30:00+02:00", True, "2026-12-14T07:30:00.000000Z"),
    ("2026-12-14T00:00:00Z", True, "2026-12-14T00:00:00.000000Z"),
    (None, True, None),
    ("  ", True, None),
])
def test_search_bounds(value, end, expected):
    assert normalize_query_bound(value, end=end) == expected


def test_text_that_is_not_a_date_is_refused_not_guessed():
    assert complete_query_bound("yesterday") == "yesterday"
    with pytest.raises(ValueError):
        normalize_query_bound("yesterday")


@pytest.mark.parametrize("value", ["2026-12-14", "2026-12-14T09:30:00"])
def test_recorded_events_must_still_state_an_exact_instant(value):
    with pytest.raises(ValueError, match="timezone"):
        normalize_timestamp(value)
