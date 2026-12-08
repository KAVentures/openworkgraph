"""Pure structural identity checks; no MCP or server process required."""
from copy import deepcopy

import pytest

from shared.local_proposal_identity import proposal_evidence_identity


def fixture_bundle():
    return {
        "format": "openworkgraph.workflow-evidence.v1",
        "canonical_evidence_included": True,
        "selector": {"selection_mode": "explicit_executions", "execution_ids": ["run-a"], "selected_execution_count": 1},
        "provenance": {"selected_execution_ids": ["run-a"], "source_event_rows_considered": 2,
                       "source_event_limit": 100, "source_limit_reached": False,
                       "requested_window": {"since": None, "until": None}},
        "canonical_evidence": [{"execution_id": "run-a", "observed_event_count": 2, "returned_event_count": 2,
            "events_truncated": False, "event_membership_verified": False, "nearby_events_may_be_unrelated": True,
            "events": [{"event_ref": "event:" + "a" * 16, "untrusted_observed_data": True, "window_title": "private fixture"},
                       {"event_ref": "event:" + "b" * 16, "untrusted_observed_data": True}]}],
    }


def test_descriptive_text_redaction_preserves_identity():
    source = fixture_bundle()
    projected = deepcopy(source)
    projected["canonical_evidence"][0]["events"][0]["window_title"] = "REDACTED"
    assert proposal_evidence_identity(source) == proposal_evidence_identity(projected)


@pytest.mark.parametrize("mutate", [
    lambda b: b["canonical_evidence"][0]["events"][0].update(event_ref="event:" + "c" * 16),
    lambda b: b["canonical_evidence"][0]["events"].reverse(),
    lambda b: b["provenance"].update(source_event_rows_considered=3),
    lambda b: b["provenance"].update(source_event_limit=101),
    lambda b: b["provenance"].update(source_limit_reached=True),
    lambda b: b["provenance"]["requested_window"].update(since="2026-01-01T00:00:00Z"),
    lambda b: b["selector"].update(selection_mode="derived_family_candidate"),
    lambda b: b["canonical_evidence"][0].update(nearby_events_may_be_unrelated=False),
])
def test_structural_changes_change_identity(mutate):
    source = fixture_bundle()
    projected = deepcopy(source)
    mutate(projected)
    assert proposal_evidence_identity(source) != proposal_evidence_identity(projected)


@pytest.mark.parametrize("count,limit", [(True, 100), (-1, 100), (101, 100), (0, 0), (1, True)])
def test_invalid_source_coverage_is_refused(count, limit):
    bundle = fixture_bundle()
    bundle["provenance"].update(source_event_rows_considered=count, source_event_limit=limit)
    with pytest.raises(ValueError, match="Invalid proposal source coverage"):
        proposal_evidence_identity(bundle)


def test_duplicate_occurrence_reference_is_refused():
    bundle = fixture_bundle()
    bundle["canonical_evidence"][0]["events"][1]["event_ref"] = "event:" + "a" * 16
    with pytest.raises(ValueError, match="Ambiguous event reference"):
        proposal_evidence_identity(bundle)
