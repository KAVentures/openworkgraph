"""The proposal evidence pin covers the evidence, not the moment it was read."""
from __future__ import annotations

from shared.external_ai_proposal import evidence_pin


def _bundle(until="2026-12-07T20:00:00Z", app="Gmail"):
    return {"canonical_evidence": [{"execution_id": "x", "events": [{"app": app}]}],
            "provenance": {"source_limit_reached": False,
                           "gateway_source_coverage": {"snapshot_until": until, "complete": True}}}


def test_pin_ignores_the_read_moment():
    assert evidence_pin(_bundle()) == evidence_pin(_bundle(until="2026-12-07T20:00:05Z"))


def test_pin_changes_with_the_evidence_or_its_coverage():
    assert evidence_pin(_bundle()) != evidence_pin(_bundle(app="Salesforce"))
    other = _bundle()
    other["provenance"]["gateway_source_coverage"]["complete"] = False
    assert evidence_pin(_bundle()) != evidence_pin(other)


def test_pin_does_not_mutate_the_bundle():
    b = _bundle()
    evidence_pin(b)
    assert b["provenance"]["gateway_source_coverage"]["snapshot_until"] == "2026-12-07T20:00:00Z"
