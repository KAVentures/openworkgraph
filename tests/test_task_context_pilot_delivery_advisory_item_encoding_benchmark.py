"""Matched exact categorical serialization experiments, including incomplete scans."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_encoding_benchmark as benchmark
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from test_task_context_pilot_delivery_advisory_item_projection import (
    corpus, SOURCE_PIN, REPORT_PIN, FAILURE,
)


def compare(corpus, value, **kwargs):
    return benchmark.compare(corpus, SOURCE_PIN, REPORT_PIN, value, **kwargs)


@pytest.mark.parametrize('kind', compact.KINDS)
@pytest.mark.parametrize('filters', [{}, {'packet_numbers': [1]}, {'required_flags': [FAILURE]},
                                     {'first_snapshot': 2},
                                     {'comparison_state': items.STATES[2]}])
def test_complete_normalized_population_equal(corpus, kind, filters):
    value = items.query(kind, max_rows=1, **filters)
    result = compare(corpus, value, max_pages=32)
    comparison = result['matching_population_comparison']
    assert comparison['both_matching_populations_complete']
    assert comparison['complete_categorical_row_equality_verified']
    assert comparison['overlap_row_digest_mismatches'] == 0
    assert comparison['flat_only_emitted_occurrences'] == comparison['compact_only_emitted_occurrences'] == 0
    assert result['flat']['emitted_occurrence_inventory_sha256'] == result['compact']['emitted_occurrence_inventory_sha256']
    assert result['flat']['emitted_rows'] == result['compact']['emitted_rows']
    assert comparison['matching_categorical_rows'] == result['flat']['emitted_rows']
    measured = result['serialization_measurement']
    assert measured['flat_minus_compact_complete_population_bytes'] == (
        result['flat']['page_bytes'] - result['compact']['page_bytes'])
    assert not measured['token_usage_measured']
    assert not measured['provider_cost_measured']
    assert not measured['latency_measured']
    assert not measured['raw_evidence_semantic_equivalence_established']
    assert not result['historical_completeness_verified']
    assert not result['execution_authorized']
    assert not result['external_distribution_authorized']


def test_repeated_disagreement_can_be_compacted_without_losing_occurrences(corpus):
    value = items.query('round_item', comparison_state=items.STATES[2], max_rows=1)
    result = compare(corpus, value)
    assert result['flat']['page_count'] == 2
    assert result['compact']['page_count'] == 1
    assert result['flat']['emitted_rows'] == result['compact']['emitted_rows'] == 2
    assert result['compact']['emitted_units'] == 1
    assert result['serialization_measurement']['compact_smaller_for_complete_population']


def test_partial_page_budget_cannot_claim_complete_byte_difference(corpus):
    value = items.query('round_item', max_rows=1)
    result = compare(corpus, value, max_pages=1)
    comparison = result['matching_population_comparison']
    assert not comparison['both_matching_populations_complete']
    assert not comparison['complete_categorical_row_equality_verified']
    assert result['flat']['stop_reason'] == result['compact']['stop_reason'] == 'page_budget'
    assert result['flat']['next_cursor'] is not None
    assert result['compact']['next_cursor'] is not None
    assert result['serialization_measurement']['flat_minus_compact_complete_population_bytes'] is None
    assert result['serialization_measurement']['compact_smaller_for_complete_population'] is None


def test_partial_scans_can_cover_different_occurrence_prefixes(corpus):
    value = items.query('round_item', max_rows=1)
    result = compare(corpus, value, max_pages=2)
    comparison = result['matching_population_comparison']
    assert not comparison['both_matching_populations_complete']
    assert comparison['overlap_row_digest_mismatches'] == 0
    assert comparison['flat_only_emitted_occurrences'] > 0
    assert comparison['compact_only_emitted_occurrences'] > 0


def test_aggregate_byte_budget_counts_actual_page_bytes(corpus):
    value = items.query('round_item', max_rows=1)
    result = compare(corpus, value, max_pages=32, max_total_bytes=4096)
    for arm in ('flat', 'compact'):
        row = result[arm]
        assert row['page_bytes'] <= 4096
        assert row['page_bytes'] == sum(page['page_bytes'] for page in row['pages'])
        assert row['stop_reason'] == 'aggregate_byte_budget'
        assert row['remaining_rows'] > 0
    assert result['serialization_measurement']['flat_minus_compact_complete_population_bytes'] is None


def test_zero_match_population_is_explicit(corpus):
    value = items.query('round_item', first_snapshot=1, last_snapshot=1)
    result = compare(corpus, value)
    assert result['matching_population_comparison']['complete_categorical_row_equality_verified']
    assert result['flat']['emitted_rows'] == result['compact']['emitted_rows'] == 0
    assert result['flat']['page_count'] == result['compact']['page_count'] == 1
    assert result['flat']['stop_reason'] == result['compact']['stop_reason'] == 'complete'


@pytest.mark.parametrize('kwargs', [{'max_pages': 0}, {'max_pages': 129}, {'max_pages': True},
                                    {'max_total_bytes': 4095},
                                    {'max_total_bytes': 16 * 1024 * 1024 + 1}])
def test_invalid_experiment_limits(corpus, kwargs):
    with pytest.raises(ValueError):
        compare(corpus, items.query('round_item'), **kwargs)


def test_original_item_mode_refused(corpus):
    with pytest.raises(ValueError):
        compare(corpus, items.query('original_item'))


def test_determinism_and_no_input_mutation(corpus):
    original = deepcopy(corpus)
    value = items.query('round_item', max_rows=1)
    saved = deepcopy(value)
    first = compare(corpus, value)
    assert first == compare(corpus, value)
    assert corpus == original and value == saved
    assert first[benchmark.PIN] == evidence.digest({k: v for k, v in first.items() if k != benchmark.PIN})


def test_duplicate_occurrence_rejected(corpus):
    page = items.page(*corpus, SOURCE_PIN, REPORT_PIN, items.query('round_item', max_rows=1))
    row = page['rows'][0]
    values = {}
    benchmark._accumulate([row], values)
    with pytest.raises(ValueError, match='Duplicate'):
        benchmark._accumulate([row], values)
