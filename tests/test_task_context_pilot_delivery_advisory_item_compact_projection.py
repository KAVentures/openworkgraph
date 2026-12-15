"""Lossless grouping and exact bounded coverage for compact item queries."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_item_projection as items
from test_task_context_pilot_delivery_advisory_item_projection import (
    corpus, SOURCE_PIN, REPORT_PIN, FAILURE, REAPPEARED, sha,
)


def page(corpus, value, cursor=None):
    return compact.page(*corpus, SOURCE_PIN, REPORT_PIN, value, cursor)


def order(row):
    return (row['snapshot_number'], row['packet_number'], row['round_number'] or 0, row['item_number'])


def collect(corpus, value):
    cursor = None
    groups = []
    occurrences = 0
    while True:
        result = page(corpus, value, cursor)
        coverage = result['coverage']
        assert coverage['groups_before_page'] == len(groups)
        assert coverage['occurrences_before_page'] == occurrences
        groups.extend(result['rows'])
        occurrences += coverage['returned_occurrences']
        assert coverage['remaining_matching_groups'] == coverage['matching_groups'] - len(groups)
        assert coverage['remaining_matching_occurrences'] == coverage['matching_occurrences'] - occurrences
        assert len(evidence.canonical(result)) <= value['item_query']['max_bytes']
        cursor = result['next_cursor']
        if cursor is None:
            return groups


@pytest.mark.parametrize('kind', compact.KINDS)
@pytest.mark.parametrize('filters', [
    {}, {'item_selectors': [(1, 1)]}, {'packet_numbers': [3]},
    {'required_flags': [FAILURE]}, {'required_flags': [FAILURE, REAPPEARED], 'flag_match': 'any'},
    {'first_snapshot': 2, 'last_snapshot': 3},
    {'comparison_state': items.STATES[2]},
    {'comparison_state': items.STATES[0]},
])
def test_compact_expansion_matches_exact_original_filtered_rows(corpus, kind, filters):
    base = items.query(kind, max_rows=100, max_bytes=65536, **filters)
    value = compact.query(base)
    result = page(corpus, value)
    expanded = sorted([row for group in result['rows'] for row in compact.expand(group)], key=order)
    original = items.page(*corpus, SOURCE_PIN, REPORT_PIN, base)
    assert expanded == original['rows']
    assert result['coverage']['matching_occurrences'] == original['coverage']['matching_rows']
    assert result['coverage']['total_occurrences_before_filters'] == original['coverage']['total_rows_before_filters']
    assert result['coverage']['excluded_occurrences'] == original['coverage']['excluded_by_filters']
    assert result['coverage']['all_matching_groups_on_this_page']
    assert not result['historical_completeness_verified']
    assert not result['provider_delivery_verified']
    assert not result['external_distribution_authorized']
    assert not result['execution_authorized']


@pytest.mark.parametrize('kind', compact.KINDS)
@pytest.mark.parametrize('size', [1, 2, 3, 10])
def test_group_and_occurrence_pagination(corpus, kind, size):
    base = items.query(kind, max_rows=size, max_bytes=65536)
    collected = collect(corpus, compact.query(base))
    complete = page(corpus, compact.query(items.query(kind, max_rows=100, max_bytes=65536)))
    assert collected == complete['rows']
    assert sum(len(row['occurrences']) for row in collected) == complete['coverage']['matching_occurrences']


def test_repeated_round_group_keeps_different_round_ordinals(corpus):
    base = items.query('round_item', item_selectors=[(1, 1)],
                       comparison_state=items.STATES[2])
    result = page(corpus, compact.query(base))
    assert len(result['rows']) == 1
    row = result['rows'][0]
    assert row['intake_bundle_sha256'] == sha('split')
    assert [(obs['snapshot_number'], obs['round_number']) for obs in row['occurrences']] == [
        (2, 2), (3, 1)]
    assert row['comparison']['comparison_state'] == items.STATES[2]
    assert row['total_occurrences_before_filters'] == 2
    assert result['coverage']['matching_occurrences'] == 2


def test_window_counts_omitted_occurrence_within_group(corpus):
    base = items.query('round_item', item_selectors=[(1, 1)],
                       comparison_state=items.STATES[2], first_snapshot=3)
    result = page(corpus, compact.query(base))
    row = result['rows'][0]
    assert row['total_occurrences_before_filters'] == 2
    assert len(row['occurrences']) == 1
    assert row['occurrences'][0]['snapshot_number'] == 3
    assert result['coverage']['matching_occurrences'] == 1
    assert result['coverage']['excluded_occurrences'] == 8


def test_missing_snapshot_groups_remain_separate_from_declared_zero(corpus):
    base = items.query('snapshot_item', comparison_state='not_declared')
    result = page(corpus, compact.query(base))
    assert len(result['rows']) == 3
    assert all(row['comparison'] is None and row['intake_bundle_sha256'] is None
               and row['occurrences'][0]['round_number'] is None for row in result['rows'])
    assert result['coverage']['matching_occurrences'] == 3


def test_row_array_measurement_is_exact_and_not_a_token_estimate(corpus):
    value = compact.query(items.query('round_item', item_selectors=[(1, 1)],
                                      comparison_state=items.STATES[2]))
    result = page(corpus, value)
    measurement = result['serialization_measurement']
    rows = result['rows']
    expanded = [r for g in rows for r in compact.expand(g)]
    assert measurement['returned_group_count'] == 1
    assert measurement['returned_occurrence_count'] == 2
    assert measurement['compact_row_array_bytes'] == len(evidence.canonical(rows))
    assert measurement['expanded_row_array_bytes'] == len(evidence.canonical(expanded))
    assert measurement['compact_row_array_bytes'] < measurement['expanded_row_array_bytes']
    assert not measurement['token_usage_measured']
    assert not measurement['provider_cost_measured']


def test_exact_byte_budget_and_empty_population(corpus):
    value = compact.query(items.query('round_item', max_rows=100, max_bytes=4096))
    result = page(corpus, value)
    assert 0 < len(result['rows']) < result['coverage']['matching_groups']
    assert len(evidence.canonical(result)) <= 4096
    groups = collect(corpus, value)
    assert sum(len(row['occurrences']) for row in groups) == 9
    empty = page(corpus, compact.query(items.query('round_item', first_snapshot=1, last_snapshot=1)))
    assert empty['rows'] == []
    assert empty['coverage']['matching_groups'] == empty['coverage']['matching_occurrences'] == 0
    assert empty['next_cursor'] is None


def test_query_and_cursor_kind_bound(corpus):
    base = items.query('round_item', max_rows=1)
    value = compact.query(base)
    result = page(corpus, value)
    cursor = result['next_cursor']
    assert cursor['format'] == compact.CURSOR
    with pytest.raises(ValueError):
        items.page(*corpus, SOURCE_PIN, REPORT_PIN, base, cursor)
    original_cursor = items.page(*corpus, SOURCE_PIN, REPORT_PIN, base)['next_cursor']
    with pytest.raises(ValueError):
        page(corpus, value, original_cursor)
    with pytest.raises(ValueError):
        page(corpus, compact.query(items.query('round_item', max_rows=2)), cursor)
    with pytest.raises(ValueError):
        compact.page(*corpus, '0' * 64, REPORT_PIN, value, cursor)


@pytest.mark.parametrize('fault', ['zero', 'negative', 'bool', 'too_large', 'extra', 'wrong_format'])
def test_bad_compact_cursor(corpus, fault):
    value = compact.query(items.query('round_item', max_rows=1))
    cursor = page(corpus, value)['next_cursor']
    if fault == 'zero':
        cursor['offset'] = 0
    elif fault == 'negative':
        cursor['offset'] = -1
    elif fault == 'bool':
        cursor['offset'] = True
    elif fault == 'too_large':
        cursor['offset'] = 9999
    elif fault == 'extra':
        cursor['approved'] = True
    else:
        cursor['format'] = 'other'
    with pytest.raises(ValueError):
        page(corpus, value, cursor)


@pytest.mark.parametrize('fault', ['empty', 'wrong_total', 'extra', 'occurrence_extra',
                                  'different_pin', 'duplicate_occurrence', 'bad_order'])
def test_expansion_refuses_invalid_group(corpus, fault):
    value = compact.query(items.query('round_item', item_selectors=[(1, 1)],
                                      comparison_state=items.STATES[2]))
    row = deepcopy(page(corpus, value)['rows'][0])
    if fault == 'empty':
        row['occurrences'] = []
    elif fault == 'wrong_total':
        row['total_occurrences_before_filters'] = 1
    elif fault == 'extra':
        row['private_path'] = '/private/path'
    elif fault == 'occurrence_extra':
        row['occurrences'][0]['private_path'] = '/private/path'
    elif fault == 'different_pin':
        row['comparison_report_sha256'] = 'invalid'
    elif fault == 'duplicate_occurrence':
        row['occurrences'][1] = deepcopy(row['occurrences'][0])
    else:
        row['occurrences'].reverse()
    with pytest.raises(ValueError):
        compact.expand(row)


def test_original_item_mode_refused():
    with pytest.raises(ValueError):
        compact.query(items.query('original_item'))


def test_determinism_and_no_input_mutation(corpus):
    original = deepcopy(corpus)
    value = compact.query(items.query('round_item', max_rows=1))
    query = deepcopy(value)
    first = page(corpus, value)
    assert first == page(corpus, value)
    assert corpus == original and value == query
    assert first[compact.PIN] == evidence.digest({k: v for k, v in first.items() if k != compact.PIN})
