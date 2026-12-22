"""Hosted proposal citations cannot escape their redacted event inventory."""
from copy import deepcopy
import json
from types import SimpleNamespace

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
                                       _hosted_proposal_pin)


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


def test_registered_hosted_proposal_roundtrip_scope_and_projection(tmp_path, monkeypatch):
    """Use real Gateway reconstruction/redaction and registered tool callbacks.

    Only MCP registration and the already-validated OAuth context are mocked;
    this is not a wire-protocol or JWT-signature integration test.
    """
    from gateway import public_plugin_mcp as plugin
    from gateway.workflow_evidence import repeated_workflows
    from shared.external_ai_proposal import FORMAT, SECTIONS, digest

    db = GatewayDB(f"sqlite:///{tmp_path / 'hosted-roundtrip.db'}")
    db.init()
    for name in ("alice", "bob"):
        principal = Principal("fixture-device", "device", "acme", name, name, frozenset({"evidence:write"}))
        events = []
        for day in (1, 2, 3):
            for i, app in enumerate(("Gmail", "Salesforce", "Google Sheets")):
                events.append({
                    "event_id": f"{name}-{day}-{i}",
                    "observed_at": f"2026-10-0{day}T09:0{i}:00Z",
                    "source": "desktop", "event_type": "focus_span", "app": app,
                    "window_title": app, "duration_seconds": 60, "session_id": f"s{day}",
                })
        assert db.insert_events(principal, events)[0] == len(events)
    for key, value in {
        "OWG_PLUGIN_OAUTH_ISSUER": "https://issuer.example.invalid",
        "OWG_PLUGIN_RESOURCE_URL": "https://gateway.example.invalid/mcp",
        "OWG_PLUGIN_OAUTH_JWKS_URL": "https://issuer.example.invalid/jwks",
        "OWG_PLUGIN_PROFILE_KEY": "fixture-profile-key",
        "OWG_PLUGIN_REQUIRED_SCOPE": "work:read",
    }.items():
        monkeypatch.setenv(key, value)

    class Registry:
        def __init__(self, *args, **kwargs):
            self.callbacks = {}
            self.resources = {}
            self.prompts = {}
            self._lowlevel_server = SimpleNamespace(instructions=kwargs.get("instructions"))

        @property
        def instructions(self):
            return self._lowlevel_server.instructions

        def tool(self, *args, **kwargs):
            def register(callback):
                self.callbacks[callback.__name__] = callback
                return callback
            return register

        def resource(self, uri):
            def register(callback):
                self.resources[uri] = callback
                return callback
            return register

        def prompt(self):
            def register(callback):
                self.prompts[callback.__name__] = callback
                return callback
            return register

    token = SimpleNamespace(subject="alice", claims={"owg_org_id": "acme", "owg_actor_id": "alice"},
                            scopes=["work:read"], expires_at=4_102_444_800)
    monkeypatch.setattr(plugin, "MCPServer", Registry)
    monkeypatch.setattr(plugin, "get_access_token", lambda: token)
    registry = plugin.create_public_mcp(db=db)
    assert "openworkgraph://automation-capabilities" in registry.resources
    assert "find_automation_opportunities" in registry.prompts
    assert "get_automation_capabilities" not in registry.callbacks
    call = registry.callbacks["get_workflow_evidence"]
    candidates = repeated_workflows(db, organization_id="acme", actor_id="alice", min_runs=2)
    ids = ",".join(candidates["candidate_clusters"][0]["execution_ids"][:2])

    def prepare(**extra):
        return call(execution_ids=ids, include_proposal_request=True, **extra)

    prepared = prepare(detail="minimal", source_event_limit=10, max_runs=1)
    request = prepared["proposal_request"]
    assert request["evidence_pin_kind"] == "hosted_scoped_hmac_v1"
    assert request["proposal_shape"]["evidence_sha256"] == request["evidence_sha256"]
    assert request["proposal_shape"]["sections"] == {key: [] for key in SECTIONS}
    assert request["required_sections"] == list(SECTIONS)
    assert request["citation_shape"] == {"execution_id": "exact execution_id", "event_id": "exact event_id"}
    assert "No execution is authorized." in request["instructions"]
    assert "hosted_citation_inventory" in request["instructions"]
    assert request["review_parameters"]["source_event_limit"] == 10
    assert request["review_parameters"]["max_runs"] == 1
    assert "considered_source_sha256" not in prepared["provenance"]["gateway_source_coverage"]
    pair = request["hosted_citation_inventory"]["citation_pairs"][0]
    assert pair["event_id"].startswith("alice-")
    assert "bob-" not in json.dumps(prepared)
    sections = {key: [{"kind": "unknown", "text": "Unresolved", "citations": []}] for key in SECTIONS}
    sections["goal"] = [{"kind": "observed", "text": "Observed app activity", "citations": [pair]}]
    authored = {"format": FORMAT, "evidence_sha256": request["evidence_sha256"], "sections": sections}
    arguments = {**request["review_parameters"], "proposal_json": json.dumps(authored),
                 "evidence_sha256": request["evidence_sha256"]}

    # Invalid hosted JSON must be refused before source retrieval, not
    # after spending the proposal evidence read budget.
    def unexpected_read(*args, **kwargs):
        pytest.fail("invalid hosted JSON reached evidence retrieval")

    with monkeypatch.context() as patch:
        patch.setattr(plugin, "workflow_evidence", unexpected_read)
        for malformed in (
            '{"sections":{},"sections":{}}',
            '{"sections":{"invalid":NaN}}',
            '{"sections":{"invalid":1e999}}',
            '{"sections":{"invalid":"\\ud800"}}',
            '{"sections":' + '[' * 40 + '0' + ']' * 40 + '}',
            'x' * 1_000_001,
            '[]',
        ):
            with pytest.raises(plugin.ToolError, match="Invalid proposal window or integrity pin"):
                call(**{**arguments, "proposal_json": malformed})

    review = call(**arguments)
    assert review["evidence_sha256"] == request["evidence_sha256"]
    assert review["proposal_sha256"] == digest(authored)
    assert review["schema_and_citation_membership_validated"] is True
    assert review["execution_authorized"] is False
    receipt = review.pop("review_sha256")
    assert receipt == digest(review)

    with pytest.raises(plugin.ToolError):
        call(**{**arguments, "source_event_limit": 11})
    forged = deepcopy(authored)
    forged["sections"]["goal"][0]["citations"][0]["event_id"] = "bob-1-0"
    with pytest.raises(plugin.ToolError):
        call(**{**arguments, "proposal_json": json.dumps(forged)})

    # The fixed replay interval remains stable as the retention floor advances.
    from datetime import datetime, timezone
    from gateway.lifecycle import set_retention_policy

    class RetentionClock(datetime):
        instant = datetime(2026, 10, 10, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

    with monkeypatch.context() as patch:
        patch.setattr("gateway.lifecycle.datetime", RetentionClock)
        set_retention_policy(db, "acme", 30)
        fixed = prepare(freeze_replay_window=True, until="2026-10-04T00:00:00Z")
        request_fixed = fixed["proposal_request"]
        fixed_args = request_fixed["review_parameters"]
        assert fixed_args["since"] == "2026-10-01T09:00:00.000000Z"
        assert request_fixed["fixed_window"]["database_snapshot_or_authorization_lock"] is False
        assert request_fixed["fixed_window"]["lower_bound_may_exclude_later_backfill"] is True
        fixed_pair = request_fixed["hosted_citation_inventory"]["citation_pairs"][0]
        fixed_proposal = deepcopy(authored)
        fixed_proposal["evidence_sha256"] = request_fixed["evidence_sha256"]
        fixed_proposal["sections"]["goal"][0]["citations"] = [fixed_pair]
        replay_fixed = {**fixed_args, "proposal_json": json.dumps(fixed_proposal),
                        "evidence_sha256": request_fixed["evidence_sha256"]}
        RetentionClock.instant = datetime(2026, 10, 11, tzinfo=timezone.utc)
        assert call(**replay_fixed)["schema_and_citation_membership_validated"] is True
        with pytest.raises(plugin.ToolError, match="preparation only"):
            call(**replay_fixed, freeze_replay_window=True)
        RetentionClock.instant = datetime(2026, 11, 5, tzinfo=timezone.utc)
        with pytest.raises((plugin.ToolError, ValueError)):
            call(**replay_fixed)
        set_retention_policy(db, "acme", None)

    # A credential's expiration is checked before release, and a different
    # actor cannot use the original scope's selected execution IDs or pin.
    token.expires_at = 1
    with pytest.raises(plugin.ToolError, match="access changed"):
        call(**arguments)
    token.expires_at = 4_102_444_800
    token.claims["owg_actor_id"] = "bob"
    token.subject = "bob"
    with pytest.raises((plugin.ToolError, ValueError)):
        call(**arguments)


def test_hosted_request_metadata_preserves_schema_without_private_pin_or_hidden_coverage():
    from gateway.public_plugin_mcp import _hosted_request_metadata
    from shared.external_ai_proposal import FORMAT, SECTIONS, prepare

    def occurrence(rid, letter):
        return {"execution_id": rid, "observed_event_count": 1, "returned_event_count": 1,
                "events_truncated": False, "event_membership_verified": False,
                "nearby_events_may_be_unrelated": True,
                "events": [{"event_ref": "event:" + letter * 16, "untrusted_observed_data": True}]}

    bundle = {"format": "openworkgraph.workflow-evidence.v1", "canonical_evidence_included": True,
              "provenance": {"source_limit_reached": False, "selected_execution_ids": [RUN, OTHER]},
              "canonical_evidence": [occurrence(RUN, "a"), occurrence(OTHER, "b")]}
    original = prepare(bundle)
    visible = _bundle([{"event_id": "visible"}])
    hosted_pin = "d" * 64
    result = _hosted_request_metadata(original, visible, hosted_pin)
    assert result["proposal_shape"] == {
        "format": FORMAT, "evidence_sha256": hosted_pin, "sections": {key: [] for key in SECTIONS}
    }
    assert result["required_sections"] == list(SECTIONS)
    assert result["claim_kinds"] == ["observed", "inferred", "proposed", "unknown"]
    assert [row["execution_id"] for row in result["coverage"]] == [RUN]
    assert original["evidence_sha256"] not in json.dumps(result)
    assert OTHER not in json.dumps(result)
    assert "No execution is authorized." in result["instructions"]
    assert "hosted_citation_inventory" in result["instructions"]
