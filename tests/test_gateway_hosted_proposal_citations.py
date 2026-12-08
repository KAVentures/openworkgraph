"""Hosted proposal citations cannot escape their redacted event inventory."""
from copy import deepcopy

import pytest

from gateway.db import GatewayDB
from gateway.lifecycle import (
    delete_evidence,
    proposal_visibility_conflict,
    proposal_visibility_state,
    set_retention_policy,
)
from gateway.auth import Principal
from gateway.public_plugin_mcp import _hosted_citations_to_refs, _hosted_proposal_pairs


RUN = "execution:" + "a" * 16
OTHER = "execution:" + "b" * 16
REF = "event:" + "c" * 16


def _bundle(events, run=RUN):
    return {"canonical_evidence": [{"execution_id": run, "events": events}]}


def _proposal(citation):
    return {"sections": {"goal": [{"citations": [citation]}]}}


def test_hosted_exact_citation_translation():
    source = _bundle([{"event_id": "visible", "event_ref": REF}])
    visible = _bundle([{"event_id": "visible"}])
    proposal = _proposal({"execution_id": RUN, "event_id": "visible"})
    result = _hosted_citations_to_refs(source, deepcopy(proposal), visible)
    assert result == _proposal({"execution_id": RUN, "event_ref": REF})
    assert proposal["sections"]["goal"][0]["citations"][0]["event_id"] == "visible"
    inventory = _hosted_proposal_pairs(source, visible)
    assert inventory["citation_pairs"] == [{"execution_id": RUN, "event_id": "visible"}]
    assert inventory["uncitable_canonical_occurrences"] == 0


@pytest.mark.parametrize("citation, visible", [
    ({"execution_id": RUN, "event_id": "private@example.test"}, _bundle([{"event_id": "[REDACTED]"}])),
    ({"execution_id": RUN, "event_id": "[REDACTED]"}, _bundle([{"event_id": "[REDACTED]"}])),
    ({"execution_id": RUN, "event_id": "private@example.test"}, _bundle([])),
    ({"execution_id": OTHER, "event_id": "private@example.test"}, _bundle([{"event_id": "private@example.test"}], OTHER)),
    ({"execution_id": RUN, "event_ref": REF}, _bundle([{"event_id": "private@example.test"}])),
    ({"execution_id": [], "event_id": "private@example.test"}, _bundle([{"event_id": "private@example.test"}])),
    ({"execution_id": RUN, "event_id": "private@example.test"}, _bundle([{"event_id": "private@example.test"}] * 2)),
])
def test_hidden_ambiguous_or_wrong_shape_citations_refused(citation, visible):
    source = _bundle([{"event_id": "private@example.test", "event_ref": REF}])
    with pytest.raises(ValueError):
        _hosted_citations_to_refs(source, _proposal(citation), visible)


def test_ambiguous_canonical_pair_refused_and_not_advertised():
    source = _bundle([{"event_id": "duplicate", "event_ref": REF}] * 2)
    visible = _bundle([{"event_id": "duplicate"}])
    with pytest.raises(ValueError):
        _hosted_citations_to_refs(source, _proposal({"execution_id": RUN, "event_id": "duplicate"}), visible)
    inventory = _hosted_proposal_pairs(source, visible)
    assert inventory["citation_pairs"] == []
    assert inventory["uncitable_canonical_occurrences"] == 2


def test_lifecycle_fence_is_shared_and_tenant_scoped(tmp_path):
    db = GatewayDB(f"sqlite:///{tmp_path / 'hosted-fence.db'}")
    db.init()
    for org in ("acme", "other"):
        principal = Principal("device-token", "device", org, "actor", "device", frozenset({"evidence:write"}))
        assert db.insert_events(principal, [{"event_id": "event", "observed_at": "2026-10-01T09:00:00Z",
                                             "event_type": "focus_span"}])[0] == 1
    bundle = {"provenance": {"gateway_source_coverage": {"first_considered_at": "2026-10-01T09:00:00Z"}}}
    initial = proposal_visibility_state(db, "acme")
    assert proposal_visibility_conflict(db, "acme", initial, bundle) is None
    assert delete_evidence(db, "other") == 1
    assert proposal_visibility_conflict(db, "acme", initial, bundle) is None
    assert delete_evidence(db, "acme", actor_id="missing") == 0
    assert proposal_visibility_conflict(db, "acme", initial, bundle) is None
    assert delete_evidence(db, "acme") == 1
    assert "deleted" in proposal_visibility_conflict(db, "acme", initial, bundle)
    fresh = proposal_visibility_state(db, "acme")
    set_retention_policy(db, "acme", 10)
    assert "policy changed" in proposal_visibility_conflict(db, "acme", fresh, bundle)
