"""Mixed context units and occurrence coverage remain separate and exact."""
from copy import deepcopy
import json

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from test_task_context_pilot_delivery_advisory_item_projection import (
    corpus, SOURCE_PIN, REPORT_PIN, FAILURE,
)


@pytest.fixture
def full(corpus):
    timeline, reports, originals, rounds = corpus
    for report in reports:
        report['packet_count'] = len(report['packets'])
        for packet in report['packets']:
            packet.update(chain_state='not_registered', declared_human_review_count=0,
                          suggested_local_operation='inspect_retained_history')
            for round_row in packet['retained_rounds']:
                counts = round_row['member_state_counts']
                round_row['declared_complete_return_population'] = counts['returned'] == sum(counts.values())
    return corpus


def queries():
    return [
        mixed.entry(evidence.query('packet', max_rows=1)),
        mixed.entry(items.query('original_item', required_flags=[FAILURE], max_rows=1)),
        mixed.entry(compact.query(items.query('round_item', max_rows=1))),
    ]


def build(full, value):
    return mixed.build(full, SOURCE_PIN, REPORT_PIN, value)


def decoded(files, receipt):
    return [json.loads(files[row['file']]) for row in receipt['pages']]


def test_exact_mixed_round_robin_and_coverage(full):
    value = mixed.plan(queries(), max_pages=48)
    files, receipt = build(full, value)
    assert receipt['all_query_populations_included']
    assert [row['unit_kind'] for row in receipt['queries']] == ['row', 'item_row', 'item_group']
    assert [row['matching_units'] for row in receipt['queries']] == [9, 2, 6]
    assert [row['matching_rows'] for row in receipt['queries']] == [9, 2, 9]
    assert [row['emitted_rows'] for row in receipt['queries']] == [9, 2, 9]
    assert [row['query_number'] for row in receipt['pages'][:6]] == [1, 2, 3, 1, 2, 3]
    assert sum(map(len, files.values())) <= value['max_total_bytes']
    assert sum(len(files[row['file']]) for row in receipt['pages']) == receipt['page_file_bytes']
    assert files[mixed.RECEIPT] == evidence.canonical(receipt)
    for ref, page in zip(receipt['pages'], decoded(files, receipt)):
        assert ref['page_format'] == page['format']
        assert ref['page_sha256'] == page[mixed.ADAPTERS[page['query']['format']][3]]
    assert not receipt['external_distribution_authorized']
    assert not receipt['execution_authorized']
    assert not receipt['provider_delivery_verified']
    assert not receipt['prior_context_consumption_verified']


def test_budget_partial_and_resume_preserve_both_offsets(full):
    value = mixed.plan(queries(), max_pages=2)
    files, receipt = build(full, value)
    assert [row['disposition'] for row in receipt['queries']] == [
        'partial_budget_limited', 'partial_budget_limited', 'not_emitted']
    resumed = mixed.resume(value, receipt, max_pages=48, max_total_bytes=131072)
    next_files, next_receipt = build(full, resumed)
    assert next_receipt['all_queries_complete_from_declared_start']
    assert not next_receipt['all_query_populations_included']
    for left, right in zip(receipt['queries'], next_receipt['queries']):
        assert right['units_before_start'] == left['emitted_units']
        assert right['rows_before_start'] == left['emitted_rows']
        assert right['emitted_units'] + left['emitted_units'] == left['matching_units']
        assert right['emitted_rows'] + left['emitted_rows'] == left['matching_rows']


def test_compact_resume_uses_groups_not_expanded_rows(full):
    value = mixed.plan([mixed.entry(compact.query(items.query(
        'round_item', comparison_state=items.STATES[2], max_rows=1)))], max_pages=1)
    _, receipt = build(full, value)
    assert receipt['queries'][0]['emitted_units'] == 1
    assert receipt['queries'][0]['emitted_rows'] == 2
    assert receipt['queries'][0]['disposition'] == 'complete_matching_population'
    with pytest.raises(ValueError, match='already complete'):
        mixed.resume(value, receipt, max_pages=4, max_total_bytes=65536)


@pytest.mark.parametrize('budget', [8192, 12000, 20000, 65536])
def test_exact_total_byte_limit_includes_receipt(full, budget):
    value = mixed.plan(queries(), max_pages=48, max_total_bytes=budget)
    files, receipt = build(full, value)
    assert sum(map(len, files.values())) <= budget
    assert len(files) == receipt['page_count'] + 1
    for row in receipt['queries']:
        assert row['matching_units'] == row['units_before_start'] + row['emitted_units'] + row['remaining_units']
        assert row['matching_rows'] == row['rows_before_start'] + row['emitted_rows'] + row['remaining_rows']


def test_empty_query_is_explicit_and_completed(full):
    value = mixed.plan([mixed.entry(compact.query(items.query(
        'round_item', first_snapshot=1, last_snapshot=1)))])
    files, receipt = build(full, value)
    assert receipt['queries'][0]['matching_units'] == 0
    assert receipt['queries'][0]['matching_rows'] == 0
    assert receipt['queries'][0]['disposition'] == 'complete_matching_population'
    assert decoded(files, receipt)[0]['rows'] == []


def test_cross_format_cursor_cannot_be_substituted(full):
    base = items.query('round_item', max_rows=1)
    value = mixed.plan([mixed.entry(base)], max_pages=1)
    _, receipt = build(full, value)
    cursor = receipt['queries'][0]['resume_cursor']
    with pytest.raises(ValueError):
        mixed.entry(compact.query(base), cursor)
    with pytest.raises(ValueError):
        mixed.entry(evidence.query('round', max_rows=1), cursor)


def test_duplicate_queries_and_invalid_budget_rejected():
    query = mixed.entry(items.query('original_item'))
    for rows in ([], [query, query], [query] * 9):
        with pytest.raises(ValueError):
            mixed.plan(rows)
    with pytest.raises(ValueError):
        mixed.plan([query], max_pages=0)
    with pytest.raises(ValueError):
        mixed.plan([query], max_total_bytes=1)


def test_receipt_pin_and_query_mapping_bind_resume(full):
    value = mixed.plan(queries(), max_pages=1)
    _, receipt = build(full, value)
    receipt['queries'][0]['emitted_units'] += 1
    with pytest.raises(ValueError):
        mixed.resume(value, receipt, max_pages=4, max_total_bytes=65536)


def test_determinism_and_no_input_mutation(full):
    saved = deepcopy(full)
    value = mixed.plan(queries(), max_pages=4)
    copied = deepcopy(value)
    assert build(full, value) == build(full, value)
    assert full == saved and value == copied
