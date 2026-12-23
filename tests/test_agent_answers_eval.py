"""A connected agent gets right answers about invented work, through the real app and a real MCP connection."""
from datetime import datetime, timezone

import pytest

from evals import agent_answers
from evals.simulated_workplace import PRIVATE_EMAIL, UNFINISHED, build


def test_the_answers_match_the_planted_facts():
    results = agent_answers.run()
    assert len(results) >= 45
    assert [item for item in results if not item["passed"]] == []


@pytest.mark.parametrize("moment", ["2026-12-23T00:10:00+00:00", "2026-03-01T12:00:00+00:00", "2026-07-13T23:50:00+00:00"])
def test_the_invented_work_is_the_same_whenever_it_is_built(moment):
    now = datetime.fromisoformat(moment)
    work = build(now, lambda *parts: {"resource_ref": "/".join(parts)})
    again = build(now, lambda *parts: {"resource_ref": "/".join(parts)})
    assert work.events == again.events and work.truth["events"] == len(work.events)
    times = [datetime.fromisoformat(event["observed_at"]) for event in work.events]
    assert max(times) <= now.astimezone(timezone.utc)
    assert UNFINISHED in str(work.events[-1]) and PRIVATE_EMAIL in str(work.events)
    assert sum(work.truth["events_per_day"].values()) == len(work.events)
    assert work.truth["workflow_counts"]["invoice"] >= 40
