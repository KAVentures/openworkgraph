"""Proposal input parsing is bounded before any Gateway evidence scan."""
import json

import pytest

from gateway import proposal_input as parser


@pytest.mark.parametrize("value", [
    b'{"a":1,"a":2}',
    b'{"x":{"a":1,"a":2}}',
    b'{"x":NaN}',
    b'{"x":Infinity}',
    b'{"x":-Infinity}',
    b'{"x":1e999}',
    b'{"x":-1e999}',
    b'{"x":"\\ud800"}',
    b'{"\\udfff":1}',
    b'{"x":"\xff"}',
    b'[]',
    b'null',
    b'1',
    b'',
    b'{}{}',
])
def test_strict_decoder_refuses_ambiguous_or_invalid_json(value):
    with pytest.raises(ValueError):
        parser.decode_proposal_json(value)


def test_valid_unicode_and_finite_values_preserve_shape():
    value = {"label": "Svensk vård 🔒", "nested": [True, None, 123, 1.25]}
    for raw in (json.dumps(value), json.dumps(value, ensure_ascii=False).encode(), bytearray(json.dumps(value).encode())):
        assert parser.decode_proposal_json(raw) == value


def test_byte_budget_measures_utf8_not_characters(monkeypatch):
    raw = json.dumps({"x": "å" * 10}, ensure_ascii=False)
    monkeypatch.setattr(parser, "MAX_PROPOSAL_JSON_BYTES", len(raw.encode()))
    assert parser.decode_proposal_json(raw) == {"x": "å" * 10}
    monkeypatch.setattr(parser, "MAX_PROPOSAL_JSON_BYTES", len(raw.encode()) - 1)
    with pytest.raises(ValueError, match="byte budget"):
        parser.decode_proposal_json(raw)


def test_depth_budget_and_large_container(monkeypatch):
    monkeypatch.setattr(parser, "MAX_PROPOSAL_JSON_DEPTH", 4)
    assert parser.decode_proposal_json('{"a":[[0]]}') == {"a": [[0]]}
    with pytest.raises(ValueError, match="complexity"):
        parser.decode_proposal_json('{"a":[[[0]]]}')
    monkeypatch.setattr(parser, "MAX_PROPOSAL_JSON_NODES", 4)
    assert parser.decode_proposal_json('{"a":[0,1]}') == {"a": [0, 1]}
    with pytest.raises(ValueError, match="complexity"):
        parser.decode_proposal_json('{"a":[0,1,2]}')


def test_decoder_does_not_echo_private_input():
    with pytest.raises(ValueError) as error:
        parser.decode_proposal_json('{"private-fixture-key":1,"private-fixture-key":2}')
    assert "private-fixture-key" not in str(error.value)


def test_proposal_envelope_bounds_and_pin():
    from copy import deepcopy
    from shared.external_ai_proposal import FORMAT, SECTIONS

    pin = "a" * 64
    valid = {"format": FORMAT, "evidence_sha256": pin, "sections": {
        section: [{"kind": "unknown", "text": "Unresolved", "citations": []}]
        for section in SECTIONS
    }}
    parser.validate_proposal_envelope(valid, pin)
    invalid = [{}, {**valid, "format": "wrong"}, {**valid, "evidence_sha256": "b" * 64},
               {**valid, "sections": {}}, {**valid, "unexpected": True}]
    for replacement in ([], [{}], [{"kind": "unknown", "text": "x" * 2001, "citations": []}],
                        [{"kind": "observed", "text": "x", "citations": [{}] * 21}],
                        valid["sections"]["goal"] * 21):
        altered = deepcopy(valid)
        altered["sections"]["goal"] = replacement
        invalid.append(altered)
    for proposal in invalid:
        with pytest.raises(ValueError):
            parser.validate_proposal_envelope(proposal, pin)
    with pytest.raises(ValueError):
        parser.validate_proposal_envelope(valid, "g" * 64)


@pytest.mark.parametrize("section,kind,citations,text", [
    ("goal", "unexpected", [], "Claim"),
    ("goal", "observed", [], "Claim"),
    ("goal", "inferred", [], "Claim"),
    ("policy", "observed", [{"execution_id": "run", "event_ref": "event:" + "a" * 16}], "Claim"),
    ("human_approvals", "inferred", [{"execution_id": "run", "event_ref": "event:" + "a" * 16}], "Claim"),
    ("goal", "unknown", [], "   "),
    ("goal", "observed", [{"execution_id": "run", "event_id": "evt"}], "Claim"),
    ("goal", "observed", [{"execution_id": [], "event_ref": "event:" + "a" * 16}], "Claim"),
    ("goal", "observed", [{"execution_id": "run", "event_ref": ""}], "Claim"),
    ("goal", "observed", [{"execution_id": "run", "event_ref": "event:" + "a" * 16}] * 2, "Claim"),
])
def test_preflight_refuses_invalid_claims_before_reconstruction(section, kind, citations, text):
    from shared.external_ai_proposal import FORMAT, SECTIONS

    pin = "a" * 64
    proposal = {"format": FORMAT, "evidence_sha256": pin, "sections": {
        name: [{"kind": "unknown", "text": "Unresolved", "citations": []}]
        for name in SECTIONS
    }}
    proposal["sections"][section] = [{"kind": kind, "text": text, "citations": citations}]
    with pytest.raises(ValueError):
        parser.validate_proposal_envelope(proposal, pin)


def test_preflight_keeps_hosted_and_canonical_citation_contracts_distinct():
    from shared.external_ai_proposal import FORMAT, SECTIONS

    pin = "a" * 64
    proposal = {"format": FORMAT, "evidence_sha256": pin, "sections": {
        name: [{"kind": "unknown", "text": "Unresolved", "citations": []}]
        for name in SECTIONS
    }}
    proposal["sections"]["goal"] = [{"kind": "observed", "text": "Claim",
                                    "citations": [{"execution_id": "run", "event_id": "evt"}]}]
    parser.validate_proposal_envelope(proposal, pin, citation_field="event_id")
    with pytest.raises(ValueError):
        parser.validate_proposal_envelope(proposal, pin)
    proposal["sections"]["goal"][0]["citations"] = [{"execution_id": "run", "event_ref": "event:" + "a" * 16}]
    parser.validate_proposal_envelope(proposal, pin)
    with pytest.raises(ValueError):
        parser.validate_proposal_envelope(proposal, pin, citation_field="event_id")
