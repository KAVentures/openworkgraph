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



def later(item, *, event_id="later"):
    from datetime import timedelta

    return {**item, "event_id": event_id,
            "observed_at": (datetime.fromisoformat(AT) + timedelta(seconds=30)).isoformat()}


def test_unique_later_locator_has_separate_exact_provenance():
    first = row()
    second = later(row(resolver_locator="owner/repo/issues/1"))
    result = build_continuity_context([second, first])
    resource, = result["resources"]
    assert resource["pointer_evidence_event_id"] == "observed"
    assert resource["resolver_locator"] == "owner/repo/issues/1"
    assert resource["resolver_locator_status"] == "observed"
    assert resource["resolver_locator_event_id"] == "later"
    assert resource["resolver_locator_observed_at"] == second["observed_at"]


def test_conflicting_locators_are_withheld_without_losing_resource_identity():
    first = row(resolver_locator="owner/repo/issues/1")
    second = later(row(resolver_locator="owner/repo/issues/2"))
    result = build_continuity_context([second, first])
    resource, = result["resources"]
    assert resource["resource_ref"] == REF
    assert resource["observation_count"] == 2
    assert "resolver_locator" not in resource
    assert resource["resolver_locator_status"] == "conflicting_observations"
    assert result["coverage"]["returned_resources_with_conflicting_navigation"] == 1


def test_conflicting_descriptor_fields_block_even_identical_locator():
    first = row(resolver_locator="owner/repo/issues/1", host="github.com")
    second = later(row(resolver_locator="owner/repo/issues/1", host="other.example"))
    resource, = build_continuity_context([first, second])["resources"]
    assert resource["conflicting_pointer_descriptor_fields"] == ["host"]
    assert resource["resolver_locator_status"] == "conflicting_observations"
    assert "resolver_locator" not in resource


def test_anonymous_locator_is_not_a_cited_navigation_key():
    item = row(resolver_locator="owner/repo/issues/1")
    item["event_id"] = ""
    result = build_continuity_context([item])
    resource, = result["resources"]
    assert resource["resolver_locator_status"] == "no_exact_event_citation"
    assert "resolver_locator" not in resource
    assert result["coverage"]["returned_resources_with_uncitable_navigation"] == 1


def test_missing_descriptor_cannot_be_filled_from_another_observation():
    first = row(host="github.com")
    second = later(row(resolver_locator="owner/repo/issues/1"))
    resource, = build_continuity_context([first, second])["resources"]
    assert resource["resolver_locator_status"] == "incomplete_descriptor_match"
    assert "resolver_locator" not in resource


def test_same_locator_with_equivalent_witnesses_uses_latest_exact_citation():
    first = row(resolver_locator="owner/repo/issues/1")
    second = later(row(resolver_locator="owner/repo/issues/1"))
    resource, = build_continuity_context([second, first])["resources"]
    assert resource["resolver_locator"] == "owner/repo/issues/1"
    assert resource["resolver_locator_event_id"] == "later"
