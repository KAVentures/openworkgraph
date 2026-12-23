"""Exact reference resolution tests independent of the full OWG checkout."""
from hashlib import sha256
from copy import deepcopy

import pytest

from evals import checkpoint_evidence_references as refs
from evals import checkpoint_evidence_context as codec
from test_checkpoint_evidence_context import _observations, _predicate


def _pin(row):
    return sha256(codec.canonical(row)).hexdigest()


def test_reference_order_and_three_distinct_availability_states():
    rows = _observations()
    predicates = [_predicate(1, [1]), _predicate(2, []), _predicate(3, [3])]
    requests = [('measurement', 3, None), ('predicate', 2, _pin(predicates[1])),
                ('measurement', 2, _pin(rows[1])), ('measurement', 1, None),
                ('predicate', 1, None)]
    resolved = refs.resolve(rows, predicates, 9, [1, 2, 3], requests)
    assert [(row['reference_kind'], row['ordinal']) for row in resolved] == [
        item[:2] for item in requests]
    assert resolved[0]['reference_state'] == 'outside_retained_measurement_range_or_filter'
    assert resolved[0]['evidence_status'] is None
    assert resolved[0]['row'] is resolved[0]['row_sha256'] is resolved[0]['row_byte_count'] is None
    assert resolved[1]['reference_state'] == 'resolved_retained_row'
    assert resolved[1]['evidence_status'] == 'unavailable'
    assert resolved[1]['independent_row_digest_matched'] is True
    assert resolved[1]['row'] == predicates[1]
    assert resolved[2]['evidence_status'] == 'query_not_supplied_for_population'
    assert resolved[2]['row']['measurement'] is None
    assert resolved[2]['independent_row_digest_matched'] is True
    assert resolved[3]['evidence_status'] == 'supplied'
    assert resolved[3]['row']['measurement']['matched'] == 0
    assert resolved[3]['independent_row_digest_matched'] is None
    for result in resolved[1:]:
        assert result['row_sha256'] == _pin(result['row'])
        assert result['row_byte_count'] == len(codec.canonical(result['row']))


def test_catalog_not_disclosed_and_empty_measurement_range_are_not_unavailable():
    resolved = refs.resolve([], None, 4, [1, 2], [
        ('predicate', 2, None), ('measurement', 4, None)])
    assert [row['reference_state'] for row in resolved] == [
        'predicate_catalog_not_disclosed', 'outside_retained_measurement_range_or_filter']
    assert all(row['evidence_status'] is None and row['row'] is None for row in resolved)
    with pytest.raises(ValueError, match='outside retained context'):
        refs.resolve([], None, 4, [1, 2], [('predicate', 2, '0'*64)])
    with pytest.raises(ValueError, match='outside retained context'):
        refs.resolve([], None, 4, [1, 2], [('measurement', 4, '0'*64)])


def test_wrong_digest_never_counts_as_success():
    rows = _observations()
    with pytest.raises(ValueError, match='digest differs'):
        refs.resolve(rows, None, 9, [1, 2], [('measurement', 1, 'f'*64)])
    predicates = [_predicate(1, [1]), _predicate(2, [])]
    with pytest.raises(ValueError, match='digest differs'):
        refs.resolve(rows, predicates, 9, [1, 2], [('predicate', 2, 'f'*64)])


@pytest.mark.parametrize('requests', [
    [], [('measurement', 0, None)], [('measurement', True, None)],
    [('measurement', 10, None)], [('predicate', 3, None)],
    [('predicate', True, None)], [('unknown', 1, None)],
    [('measurement', 1, 'ABC')], [('measurement', 1, 'A'*64)],
    [('measurement', 1, False)], [('measurement', 1)],
    [('measurement', 1, None), ('measurement', 1, None)],
    [('measurement', i, None) for i in range(1, 66)],
])
def test_explicit_reference_scope_and_types(requests):
    with pytest.raises(ValueError):
        refs.resolve(_observations(), None, 9, [1, 2], requests)


def test_exact_result_byte_budget_and_detached_rows():
    rows = _observations()
    requests = [('measurement', 1, None), ('measurement', 3, None)]
    result = refs.resolve(rows, None, 9, [1, 2], requests)
    size = len(codec.canonical(result))
    assert refs.resolve(rows, None, 9, [1, 2], requests, size) == result
    for maximum in (size-1, 0, True, refs.MAX_RESULT_BYTES+1):
        with pytest.raises(ValueError):
            refs.resolve(rows, None, 9, [1, 2], requests, maximum)
    expected = deepcopy(rows)
    result[0]['row']['measurement']['matched'] = 999
    assert rows == expected


def test_incomplete_or_duplicate_verified_catalog_and_duplicate_measurements_refused():
    rows = _observations()
    with pytest.raises(ValueError):
        refs.resolve(rows, [_predicate(1, [1])], 9, [1, 2], [('measurement', 1, None)])
    with pytest.raises(ValueError):
        refs.resolve(rows, [_predicate(1, [1]), _predicate(1, [1])],
                     9, [1, 2], [('measurement', 1, None)])
    with pytest.raises(ValueError):
        refs.resolve(rows+[rows[0]], None, 9, [1, 2], [('measurement', 1, None)])
    with pytest.raises(ValueError):
        refs.resolve(rows, None, 9, [2, 1], [('measurement', 1, None)])
