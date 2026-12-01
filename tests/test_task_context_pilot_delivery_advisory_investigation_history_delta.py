"""Exact local slot transition tests, independent of upstream file custody."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_history_delta as delta


def retained(label='a', size=12):
    return {'state': 'retained', 'bytes_sha256': label * 64, 'byte_count': size,
            'exact_retained_bytes_verified': True}


def missing():
    return {'state': 'not_retained', 'bytes_sha256': None, 'byte_count': None,
            'exact_retained_bytes_verified': False}


@pytest.mark.parametrize('before,after,seen,expected', [
    (None, None, {}, 'unobserved_both'),
    (missing(), None, {}, 'report_became_unobserved'),
    (retained(), None, {'a' * 64: 12}, 'report_became_unobserved'),
    (None, missing(), {}, 'observed_missing_after_gap'),
    (None, retained(), {}, 'observed_retained_after_gap'),
    (None, retained(), {'a' * 64: 12}, 'observed_retained_after_gap'),
    (missing(), missing(), {}, 'missing_both'),
    (missing(), retained(), {}, 'first_retained'),
    (missing(), retained(), {'a' * 64: 12}, 'previously_retained_reappeared'),
    (retained(), missing(), {'a' * 64: 12}, 'removed_declared'),
    (retained(), retained(), {'a' * 64: 12}, 'same_retained_bytes'),
    (retained(), retained('b'), {'a' * 64: 12}, 'replaced_with_new_bytes'),
    (retained(), retained('b'), {'a' * 64: 12, 'b' * 64: 12}, 'replaced_with_previously_retained_bytes'),
])
def test_exact_adjacent_transition(before, after, seen, expected):
    saved = deepcopy((before, after, seen))
    result = delta.compare(before, after, seen)
    assert result['change'] == expected
    assert not result['actual_artifact_creation_verified']
    assert not result['actual_artifact_deletion_verified']
    assert (before, after, seen) == saved


def test_unknown_report_does_not_claim_removal_or_reappearance():
    seen = {}
    original = retained()
    delta.observe(seen, original)
    absent = delta.compare(original, None, seen)
    returned = delta.compare(None, original, seen)
    assert absent['change'] == 'report_became_unobserved'
    assert returned['change'] == 'observed_retained_after_gap'
    assert returned['after_digest_previously_observed_in_slot']
    assert not returned['after_digest_first_observed_in_slot']


def test_explicit_missing_is_distinct_from_unknown():
    result = delta.compare(None, missing(), {})
    assert result['before'] is None
    assert result['after'] == {'state': 'not_retained', 'bytes_sha256': None, 'byte_count': None}
    assert result['after_digest_previously_observed_in_slot'] is None


@pytest.mark.parametrize('slot', [
    {}, {'state': 'unknown'}, retained(size=True), retained(size=0),
    retained(size=delta.MAX_BYTES + 1), retained('z'),
    {**retained(), 'exact_retained_bytes_verified': False},
    {**missing(), 'bytes_sha256': 'a' * 64}, {**missing(), 'byte_count': 0},
    {**missing(), 'exact_retained_bytes_verified': True},
])
def test_invalid_artifact_identity_refused(slot):
    with pytest.raises(ValueError):
        delta.compare(None, slot, {})


def test_repeated_digest_with_inconsistent_size_refused():
    with pytest.raises(ValueError):
        delta.compare(None, retained(size=13), {'a' * 64: 12})
    with pytest.raises(ValueError):
        delta.observe({'a' * 64: 12}, retained(size=13))


def test_before_inventory_must_include_exact_digest():
    with pytest.raises(ValueError):
        delta.compare(retained(), None, {})


def test_counts_include_zero_categories():
    row = delta.compare(None, None, {})
    counts = delta.counts([row, row])
    assert counts['unobserved_both'] == 2
    assert len(counts) == len(delta.ARTIFACT_CHANGES)
    assert sum(counts.values()) == 2
    with pytest.raises(ValueError):
        delta.counts([{'change': 'unknown'}])
