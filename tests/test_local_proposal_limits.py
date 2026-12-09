"""Unit regressions for shared local proposal response byte accounting."""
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
