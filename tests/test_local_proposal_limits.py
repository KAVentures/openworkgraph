"""Unit regressions for shared local proposal response byte accounting."""
import json

import pytest

from shared import local_proposal_limits as limits


@pytest.mark.parametrize("parts", [[b"abcd"], [b"a", b"b", b"cd"], [b"", b"abcd", b""]])
def test_exact_budget_is_accepted(monkeypatch, parts):
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", 4)
    buffer = bytearray()
    for chunk in parts:
        limits.append_response_chunk(buffer, chunk)
    assert buffer == b"abcd"


def test_overflow_does_not_append_partial_chunk(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", 4)
    buffer = bytearray(b"abc")
    with pytest.raises(limits.ProposalResponseTooLarge):
        limits.append_response_chunk(buffer, b"de")
    assert buffer == b"abc"
    limits.append_response_chunk(buffer, b"d")
    assert buffer == b"abcd"


def test_unicode_budget_counts_bytes_not_characters(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", 3)
    buffer = bytearray()
    limits.append_response_chunk(buffer, "å".encode("utf-8"))
    with pytest.raises(limits.ProposalResponseTooLarge):
        limits.append_response_chunk(buffer, "å".encode("utf-8"))
    assert buffer.decode("utf-8") == "å"


def test_rendered_projection_budget(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", 4)
    limits.check_response_size(4)
    with pytest.raises(limits.ProposalResponseTooLarge):
        limits.check_response_size(5)


def test_empty_response_buffer_and_zero_length_chunks():
    buffer = bytearray()
    limits.append_response_chunk(buffer, b"")
    assert buffer == b""


@pytest.mark.parametrize("payload", [
    {}, {"a": [True, None, 12, 0.125]}, {"å": "😀\\\n"},
    {"z": "\u0001", "a": {"nested": ["雪", "x"]}},
])
def test_object_size_matches_canonical_json_and_exact_boundary(monkeypatch, payload):
    expected = len(json.dumps(payload, sort_keys=True, allow_nan=False).encode("ascii"))
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", expected)
    assert limits.check_proposal_object_size(payload) == expected
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", expected - 1)
    with pytest.raises(limits.ProposalResponseTooLarge):
        limits.check_proposal_object_size(payload)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_object_size_rejects_nonfinite_values(value):
    with pytest.raises(ValueError):
        limits.check_proposal_object_size({"value": value})


def test_object_size_stops_before_encoding_later_items(monkeypatch):
    monkeypatch.setattr(limits, "MAX_PROPOSAL_RESPONSE_BYTES", 16)
    # The second value is not JSON serializable. The first exceeds the
    # budget; reaching the second would raise TypeError instead.
    with pytest.raises(limits.ProposalResponseTooLarge):
        limits.check_proposal_object_size(["x" * 32, object()])
