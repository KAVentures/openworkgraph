"""Opaque pointer identity is not display text or a truncated navigation key."""
from datetime import datetime, timezone

import pytest

from mcp_server.continuity import (
    build_continuity_context, extract_resource_pointers, observed_resource_refs,
    supplement_reference_tail,
)

REF = "owg:r:" + "a" * 32
FILE = "owg:f:" + "b" * 24
AT = datetime(2026, 10, 14, tzinfo=timezone.utc).isoformat()


def row(ref=REF, **fields):
    return {"event_id": "observed", "observed_at": AT, "metadata": {
        "resource_reference": {"resource_ref": ref, "provider": "github", "resource_kind": "issue", **fields},
    }}


@pytest.mark.parametrize("ref", [None, 42, False, [], {}, "owg:r:", " " + REF,
                                 REF + "\n", REF + "/path", REF + "?query", "owg:r:" + "a" * 129])
def test_malformed_resource_tokens_are_not_normalized_into_nodes(ref):
    assert extract_resource_pointers(row(ref)) == []
    result = build_continuity_context([row(ref)])
    assert result["resources"] == []
    assert result["candidates"] == []


@pytest.mark.parametrize("ref", ["owg:f:", FILE + " ", FILE + "#x", FILE + "\0", {"ref": FILE}])
def test_malformed_file_token_does_not_contaminate_valid_resource(ref):
    item = row()
    item["metadata"]["file_reference"] = {"file_ref": ref}
    assert [p["resource_ref"] for p in extract_resource_pointers(item)] == [REF]


@pytest.mark.parametrize("locator", [42, {}, " " + "owner/repo/issues/1", "x" * 321,
                                     "owner/repo/issues/1\n", "https://private/path",
                                     "owner/repo/issues/1?secret", "owner/repo/issues/1#fragment"])
def test_locator_is_omitted_not_transformed(locator):
    pointer, = extract_resource_pointers(row(resolver_locator=locator))
    assert pointer["resource_ref"] == REF
    assert "resolver_locator" not in pointer


def test_valid_locator_and_legacy_opaque_tokens_remain_unchanged():
    locator = "owner/repo/issues/123"
    pointer, = extract_resource_pointers(row(resolver_locator=locator))
    assert pointer["resolver_locator"] == locator
    for token in ("owg:r:synthetic0001", "owg:r:aaaaaaaa", "owg:r:Legacy_token-2"):
        assert extract_resource_pointers(row(token))[0]["resource_ref"] == token


def test_malformed_hints_are_not_stringified_or_truncated():
    pointer, = extract_resource_pointers(row(provider="x" * 65, resource_kind=42,
                                             host="github.com/path", resolution=[]))
    assert pointer == {"resource_ref": REF}


def test_invalid_identity_does_not_consume_reference_supplement_budget():
    rich = [row(" " + REF)]
    fallback = row(REF, resolver_locator="owner/repo/issues/1")
    assert observed_resource_refs(rich) == set()
    additional = supplement_reference_tail(rich, [fallback], max_resources=1)
    assert len(additional) == 1
    assert observed_resource_refs(additional) == {REF}
    assert "resolver_locator" not in additional[0]["metadata"]["resource_reference"]
