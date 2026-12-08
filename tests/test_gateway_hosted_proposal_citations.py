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
from gateway.public_plugin_mcp import (_hosted_citations_to_refs, _hosted_proposal_pairs,
                                       _hosted_proposal_pin), _hosted_proposal_pin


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


@pytest.mark.parametrize("change", ["secret", "organization_id", "actor_id", "canonical_pin", "visible"])
def test_hosted_pin_commits_to_scope_private_source_and_visible_evidence(change):
    original = {
        "secret": "fixture-secret", "organization_id": "acme", "actor_id": "alice",
        "canonical_pin": "a" * 64, "visible": _bundle([{"event_id": "visible", "app": "Gmail"}]),
    }
    pin = _hosted_proposal_pin(**original)
    assert len(pin) == 64
    assert pin != original["canonical_pin"]
    assert pin == _hosted_proposal_pin(**deepcopy(original))
    changed = deepcopy(original)
    if change == "visible":
        changed["visible"]["canonical_evidence"][0]["events"][0]["app"] = "Outlook"
    else:
        changed[change] = "b" * 64
    assert pin != _hosted_proposal_pin(**changed)


def test_hosted_pin_ignores_non_evidence_transport_fields_and_dict_key_order():
    args = {"secret": "fixture-secret", "organization_id": "acme", "actor_id": "alice",
            "canonical_pin": "a" * 64}
    before = _bundle([{"event_id": "visible", "app": "Gmail"}])
    after = _bundle([{"app": "Gmail", "event_id": "visible"}])
    after["proposal_request"] = {"server_generated": True}
    assert _hosted_proposal_pin(**args, visible=before) == _hosted_proposal_pin(**args, visible=after)


def test_hosted_pin_uses_unambiguous_identity_boundaries():
    args = {"secret": "fixture-secret", "canonical_pin": "a" * 64, "visible": _bundle([])}
    assert _hosted_proposal_pin(**args, organization_id="a|b", actor_id="c") != _hosted_proposal_pin(
        **args, organization_id="a", actor_id="b|c")


def test_hosted_pin_is_scoped_keyed_and_binds_projected_content():
    visible = _bundle([{"event_id": "visible", "window_title": "redacted title"}])
    args = {
        "secret": "synthetic-secret-for-tests-only",
        "organization_id": "tenant-one",
        "actor_id": "actor-one",
        "canonical_pin": "1" * 64,
        "visible": visible,
    }
    pin = _hosted_proposal_pin(**args)
    assert len(pin) == 64 and all(char in "0123456789abcdef" for char in pin)
    assert pin == _hosted_proposal_pin(**args)
    assert pin != args["canonical_pin"]
    for change in (
        {"organization_id": "tenant-two"},
        {"actor_id": "actor-two"},
        {"secret": "rotated-synthetic-key"},
        {"canonical_pin": "2" * 64},
        {"visible": _bundle([{"event_id": "visible", "window_title": "different redaction"}])},
        {"visible": _bundle([{"event_id": "changed", "window_title": "redacted title"}])},
        {"visible": _bundle([])},
    ):
        assert _hosted_proposal_pin(**{**args, **change}) != pin

    # Static server-authored guidance isn't part of the citation-bearing
    # inventory. A request descriptor must not make its own pin recursive.
    enriched = {**visible, "proposal_request": {"evidence_sha256": pin}}
    assert _hosted_proposal_pin(**{**args, "visible": enriched}) == pin
