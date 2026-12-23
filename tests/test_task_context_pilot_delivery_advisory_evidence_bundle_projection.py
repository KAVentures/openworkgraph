"""Bounded context packing, independent query coverage and resume behavior."""
from copy import deepcopy
import json

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as bundle
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from test_task_context_pilot_delivery_advisory_evidence_projection import source, PIN, REPORT


def make(source, queries, **kwargs):
    value = bundle.plan([bundle.entry(query) for query in queries], **kwargs)
    return value, bundle.build(*source, PIN, REPORT, value)


def decoded(files, receipt):
    return [json.loads(files[row['file']]) for row in receipt['pages']]


def test_round_robin_and_exact_receipt(source):
    queries = [evidence.query('packet', max_rows=1),
               evidence.query('transition', max_rows=1),
               evidence.query('round', max_rows=1)]
    value, (files, receipt) = make(source, queries, max_pages=48)
    assert receipt['page_count'] == 14
    assert [row['query_number'] for row in receipt['pages'][:6]] == [1, 2, 3, 1, 2, 3]
    assert receipt['all_query_populations_included']
    assert receipt['all_queries_complete_from_declared_start']
    assert [row['returned_rows'] for row in receipt['queries']] == [6, 4, 4]
    assert sum(map(len, files.values())) <= value['max_total_bytes']
    assert sum(len(files[row['file']]) for row in receipt['pages']) == receipt['page_file_bytes']
    assert files[bundle.RECEIPT] == evidence.canonical(receipt)
    for row, page in zip(receipt['pages'], decoded(files, receipt)):
        assert row['page_sha256'] == page[evidence.PIN]
        assert row['file_bytes_sha256'] == evidence.hashlib.sha256(files[row['file']]).hexdigest()
    pin = receipt[bundle.PIN]
    assert evidence.digest({k: v for k, v in receipt.items() if k != bundle.PIN}) == pin
    assert bundle.build(*source, PIN, REPORT, value) == (files, receipt)


def test_page_cap_preserves_unemitted_queries(source):
    queries = [evidence.query('packet', max_rows=1),
               evidence.query('transition', max_rows=1),
               evidence.query('round', max_rows=1)]
    value, (files, receipt) = make(source, queries, max_pages=2)
    assert receipt['page_count'] == 2
    assert [row['query_number'] for row in receipt['pages']] == [1, 2]
    first, second, third = receipt['queries']
    assert first['disposition'] == second['disposition'] == 'partial_budget_limited'
    assert third['disposition'] == 'not_emitted'
    assert third['matching_rows'] == 4
    assert third['returned_rows'] == 0
    assert third['resume_cursor'] is None
    assert not receipt['all_query_populations_included']
    assert not receipt['all_queries_complete_from_declared_start']


def test_resume_preserves_explicit_omitted_prefix(source):
    query = evidence.query('packet', max_rows=1)
    first_value, (first_files, first_receipt) = make(source, [query], max_pages=2)
    first = first_receipt['queries'][0]
    assert first['returned_rows'] == 2
    resumed = bundle.plan([bundle.entry(query, first['resume_cursor'])])
    files, receipt = bundle.build(*source, PIN, REPORT, resumed)
    second = receipt['queries'][0]
    assert second['rows_before_start_not_included'] == 2
    assert second['returned_rows'] == 4
    assert second['disposition'] == 'complete_from_declared_cursor'
    assert not receipt['all_query_populations_included']
    assert receipt['all_queries_complete_from_declared_start']
    joined = [r for page in decoded(first_files, first_receipt) + decoded(files, receipt)
              for r in page['rows']]
    assert joined == evidence.page(*source, PIN, REPORT,
                                    evidence.query('packet', max_rows=100))['rows']


def test_zero_match_query_has_explicit_empty_page(source):
    query = evidence.query('transition', first_snapshot=1, last_snapshot=1)
    value, (files, receipt) = make(source, [query])
    assert receipt['page_count'] == 1
    assert receipt['queries'][0]['matching_rows'] == 0
    assert receipt['queries'][0]['disposition'] == 'complete_matching_population'
    assert decoded(files, receipt)[0]['rows'] == []


@pytest.mark.parametrize('budget', [8192, 10000, 15000, 24000])
def test_aggregate_budget_includes_receipt_and_never_partially_emits_page(source, budget):
    queries = [evidence.query('packet', max_rows=1),
               evidence.query('transition', max_rows=1),
               evidence.query('round', max_rows=1)]
    value, (files, receipt) = make(source, queries, max_pages=48, max_total_bytes=budget)
    assert sum(map(len, files.values())) <= budget
    assert len(files) == receipt['page_count'] + 1
    for page in decoded(files, receipt):
        assert len(page['rows']) == page['coverage']['returned_rows']
        assert len(evidence.canonical(page)) <= page['query']['max_bytes']
    for row in receipt['queries']:
        assert row['matching_rows'] == (row['rows_before_start_not_included']
                                        + row['returned_rows'] + row['remaining_matching_rows'])


def test_budget_does_not_conflate_overlapping_queries(source):
    queries = [evidence.query('packet'), evidence.query('packet', packet_numbers=[1])]
    value, (files, receipt) = make(source, queries)
    assert [r['returned_rows'] for r in receipt['queries']] == [6, 3]
    assert 'distinct_provider_attempt_count' not in receipt
    assert not receipt['provider_delivery_verified']
    assert not receipt['execution_authorized']
    assert not receipt['external_distribution_authorized']
    assert receipt['resolved_original_action_count'] == 0


@pytest.mark.parametrize('kwargs', [
    {'max_pages': 0}, {'max_pages': 49}, {'max_pages': True},
    {'max_total_bytes': 8191}, {'max_total_bytes': 512 * 1024 + 1},
    {'max_total_bytes': True},
])
def test_invalid_budgets(kwargs):
    with pytest.raises(ValueError):
        bundle.plan([bundle.entry(evidence.query('packet'))], **kwargs)


def test_duplicate_query_and_invalid_population():
    row = bundle.entry(evidence.query('packet'))
    for rows in ([], [row, row], [row] * 9):
        with pytest.raises(ValueError):
            bundle.plan(rows)


def test_plan_and_query_are_immutable_inputs(source):
    query = evidence.query('round', max_rows=1)
    value = bundle.plan([bundle.entry(query)])
    original = deepcopy(value)
    source_copy = deepcopy(source)
    bundle.build(*source, PIN, REPORT, value)
    assert value == original
    assert source == source_copy


def test_wrong_cursor_scope_refused(source):
    query = evidence.query('packet', max_rows=1)
    cursor = evidence.page(*source, PIN, REPORT, query)['next_cursor']
    with pytest.raises(ValueError):
        bundle.plan([bundle.entry(evidence.query('round'), cursor)])
    cursor['timeline_sha256'] = '0' * 64
    value = bundle.plan([bundle.entry(query, cursor)])
    with pytest.raises(ValueError):
        bundle.build(*source, PIN, REPORT, value)


def test_continuation_does_not_infer_earlier_page_receipt(source):
    query = evidence.query('packet', max_rows=1)
    cursor = evidence.page(*source, PIN, REPORT, query)['next_cursor']
    cursor['offset'] = 5
    value = bundle.plan([bundle.entry(query, cursor)])
    files, receipt = bundle.build(*source, PIN, REPORT, value)
    assert receipt['queries'][0]['rows_before_start_not_included'] == 5
    assert receipt['queries'][0]['returned_rows'] == 1
    assert not receipt['all_query_populations_included']


@pytest.mark.parametrize('fault', ['gap', 'count', 'query', 'cursor', 'missing_cursor'])
def test_internal_coverage_guard(source, fault):
    query = evidence.query('packet', max_rows=1)
    page = evidence.page(*source, PIN, REPORT, query)
    state = bundle._initial(bundle.entry(query), page)
    if fault == 'gap':
        page['coverage']['rows_before_page'] = 1
    elif fault == 'count':
        page['coverage']['returned_rows'] = 2
    elif fault == 'query':
        page['query_sha256'] = '0' * 64
    elif fault == 'cursor':
        page['next_cursor']['offset'] = 2
    else:
        page['next_cursor'] = None
    with pytest.raises(ValueError):
        bundle._advance(state, page, 'page-001.json')
