"""Whole-page release context retrieval with independent byte and row accounting."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_query import releases


def entries():
    return [context.entry(query.query('release', max_rows=2)),
            context.entry(query.query('case_release', case_ids=['a'], max_rows=1)),
            context.entry(query.query('case_transition', case_ids=['e'], max_rows=2))]


def build(report, value):
    return context.build(report, report[history.PIN], value)


def test_full_bundle_round_robin_and_exact_original_page_bytes(releases):
    value = context.plan(entries(), max_pages=48)
    files, receipt = build(releases, value)
    assert receipt['all_query_populations_included']
    assert [row['matching_rows'] for row in receipt['queries']] == [4, 4, 3]
    assert [row['emitted_rows'] for row in receipt['queries']] == [4, 4, 3]
    assert [row['query_number'] for row in receipt['pages'][:6]] == [1, 2, 3, 1, 2, 3]
    assert receipt['page_count'] == 8
    cursors = [None] * 3
    for ref in receipt['pages']:
        index = ref['query_number'] - 1
        raw = files[ref['file']]
        expected = query.page(releases, releases[history.PIN], value['queries'][index]['query'], cursors[index])
        assert raw == query.canonical(expected)
        assert ref['file_bytes_sha256'] == sha256(raw).hexdigest()
        assert ref['file_bytes'] == len(raw)
        assert ref['page_sha256'] == expected[query.PIN]
        cursors[index] = expected['next_cursor']
    assert files[context.RECEIPT] == context.canonical(receipt)
    assert sum(map(len, files.values())) <= value['max_total_bytes']
    assert not receipt['execution_authorized']
    assert not receipt['prior_context_consumption_verified']


def test_page_limit_preserves_not_emitted_query_and_exact_resume(releases):
    value = context.plan(entries(), max_pages=1)
    _, receipt = build(releases, value)
    assert [row['disposition'] for row in receipt['queries']] == [
        'partial_budget_limited', 'not_emitted', 'not_emitted']
    assert receipt['queries'][0]['emitted_rows'] == 2
    assert receipt['queries'][0]['resume_cursor']['offset'] == 2
    assert receipt['queries'][1]['resume_cursor'] is None
    resumed = context.resume(releases, releases[history.PIN], value, receipt, receipt[context.PIN],
                             max_pages=48)
    files, second = build(releases, resumed)
    assert second['all_queries_complete_from_declared_start']
    assert not second['all_query_populations_included']
    assert second['queries'][0]['disposition'] == 'complete_from_declared_cursor'
    assert second['queries'][0]['rows_before_start'] == 2
    assert second['queries'][0]['emitted_rows'] == 2
    assert not second['prior_context_consumption_verified']


def test_completed_queries_are_excluded_from_resume(releases):
    value = context.plan([context.entry(query.query('release', max_rows=10)),
                          context.entry(query.query('case_release', max_rows=1))], max_pages=1)
    _, receipt = build(releases, value)
    assert receipt['queries'][0]['disposition'] == 'complete_matching_population'
    resumed = context.resume(releases, releases[history.PIN], value, receipt, receipt[context.PIN])
    assert resumed['queries'] == [value['queries'][1]]


def test_empty_matching_population_requires_emitted_empty_page(releases):
    value = context.plan([context.entry(query.query('case_transition', case_ids=['e'],
                                                    change='report_first_retained'))])
    files, receipt = build(releases, value)
    assert receipt['page_count'] == 1
    assert receipt['queries'][0]['matching_rows'] == 0
    assert receipt['queries'][0]['disposition'] == 'complete_matching_population'
    assert json.loads(files['page-001.json'])['rows'] == []
    with pytest.raises(ValueError, match='No incomplete'):
        context.resume(releases, releases[history.PIN], value, receipt, receipt[context.PIN])


def test_aggregate_budget_never_truncates_original_page(releases):
    value = context.plan([context.entry(query.query('case_release', max_rows=100, max_bytes=131072)),
                          context.entry(query.query('release', max_rows=1))],
                         max_pages=48, max_total_bytes=8192)
    files, receipt = build(releases, value)
    assert sum(map(len, files.values())) <= 8192
    assert receipt['queries'][0]['disposition'] == 'not_emitted'
    assert receipt['queries'][0]['resume_cursor'] is None
    assert receipt['queries'][1]['emitted_rows'] >= 1
    assert all(row['file_bytes'] == len(files[row['file']]) for row in receipt['pages'])


def test_zero_page_bundle_is_not_complete(releases):
    value = context.plan([context.entry(query.query('case_release', max_rows=100, max_bytes=131072))],
                         max_total_bytes=8192)
    files, receipt = build(releases, value)
    assert set(files) == {context.RECEIPT}
    assert not receipt['any_page_emitted']
    assert not receipt['all_queries_complete_from_declared_start']
    assert receipt['queries'][0]['remaining_rows'] == 20
    resumed = context.resume(releases, releases[history.PIN], value, receipt, receipt[context.PIN],
                             max_total_bytes=128 * 1024)
    assert resumed['queries'] == value['queries']
    assert build(releases, resumed)[1]['all_query_populations_included']


@pytest.mark.parametrize('fault', ['duplicate', 'bool_budget', 'zero_pages', 'extra_field', 'bad_cursor'])
def test_invalid_plan_refused(releases, fault):
    value = context.plan(entries())
    if fault == 'duplicate':
        value['queries'].append(deepcopy(value['queries'][0]))
    elif fault == 'bool_budget':
        value['max_total_bytes'] = True
    elif fault == 'zero_pages':
        value['max_pages'] = 0
    elif fault == 'extra_field':
        value['authorized'] = True
    else:
        value['queries'][0]['start_cursor'] = {'format': query.CURSOR,
            'release_history_sha256': '0' * 64, 'query_sha256': '0' * 64, 'offset': 1}
    with pytest.raises(ValueError):
        build(releases, value)


def test_resigned_tampered_prior_receipt_refused(releases):
    value = context.plan(entries(), max_pages=1)
    _, receipt = build(releases, value)
    receipt['queries'][0]['emitted_rows'] = 100
    receipt[context.PIN] = context.digest({k: v for k, v in receipt.items() if k != context.PIN})
    with pytest.raises(ValueError):
        context.resume(releases, releases[history.PIN], value, receipt, receipt[context.PIN])


def test_query_preparation_preserves_exact_public_pages(releases):
    value = query.query('case_transition', max_rows=1)
    scope = query._source(releases, releases[history.PIN])
    prepared = query._prepare(releases, scope, value)
    first = query.page(releases, releases[history.PIN], value)
    assert query._prepared_page(releases, releases[history.PIN], value, prepared) == first
    assert query._prepared_page(releases, releases[history.PIN], value, prepared,
                               first['next_cursor']) == query.page(
                                   releases, releases[history.PIN], value, first['next_cursor'])


def test_no_mutation_and_deterministic_digest(releases):
    value = context.plan(entries())
    saved = deepcopy((releases, value))
    files, receipt = build(releases, value)
    assert (files, receipt) == build(releases, value)
    assert (releases, value) == saved
    assert receipt[context.PIN] == context.digest({k: v for k, v in receipt.items() if k != context.PIN})
