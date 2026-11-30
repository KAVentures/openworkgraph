"""Cumulative release context verifies exact retained pages and continuation identity."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_context as context
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_chain as chain
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_query import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_context import entries


def material(report, value):
    files, receipt = context.build(report, report[history.PIN], value)
    return chain.stage(value, files, receipt, receipt[context.PIN])


def next_stage(report, stage, *, max_pages=48, max_total_bytes=131072):
    plan, _, receipt, expected = stage
    value = context.resume(report, report[history.PIN], plan, receipt, expected,
                           max_pages=max_pages, max_total_bytes=max_total_bytes)
    return material(report, value)


def audit(report, stages):
    return chain.audit(report, report[history.PIN], stages)


def test_exact_cumulative_coverage_across_three_stages(releases):
    first = material(releases, context.plan(entries(), max_pages=1))
    second = next_stage(releases, first, max_pages=2)
    third = next_stage(releases, second)
    result = audit(releases, [first, second, third])
    assert result['stage_count'] == 3
    assert result['query_count'] == 3
    assert result['page_count'] == 8
    assert result['all_queries_complete_from_initial_start']
    assert result['all_initial_query_populations_included']
    assert [row['emitted_rows'] for row in result['queries']] == [4, 4, 3]
    assert [row['remaining_rows'] for row in result['queries']] == [0, 0, 0]
    assert sum(row['page_count'] for row in result['queries']) == len(result['pages'])
    assert not result['prior_context_consumption_verified']
    assert not result['execution_authorized']


def test_completed_queries_are_not_repeated_and_original_ordinals_remain(releases):
    value = context.plan([context.entry(query.query('release', max_rows=10)),
                          context.entry(query.query('case_release', case_ids=['a'], max_rows=1))],
                         max_pages=1)
    first = material(releases, value)
    second = next_stage(releases, first)
    result = audit(releases, [first, second])
    assert result['queries'][0]['completed_stage_number'] == 1
    assert result['queries'][1]['completed_stage_number'] == 2
    assert all(row['original_query_number'] == 2 for row in result['pages'][1:])
    assert all(row['query_number'] == 1 for row in result['pages'][1:])


def test_initial_cursor_prefix_is_never_claimed_included(releases):
    value = query.query('case_release', case_ids=['a'], max_rows=1)
    first_page = query.page(releases, releases[history.PIN], value)
    first = material(releases, context.plan([context.entry(value, first_page['next_cursor'])],
                                           max_pages=1))
    second = next_stage(releases, first)
    result = audit(releases, [first, second])
    assert result['all_queries_complete_from_initial_start']
    assert not result['all_initial_query_populations_included']
    row = result['queries'][0]
    assert row['rows_before_initial_start'] == 1
    assert row['emitted_rows'] == 3
    assert row['remaining_rows'] == 0
    assert row['disposition'] == 'complete_from_declared_cursor'


def test_zero_progress_then_larger_budget_preserves_population(releases):
    value = context.plan([context.entry(query.query('case_release', max_rows=100, max_bytes=131072))],
                         max_total_bytes=8192)
    first = material(releases, value)
    second = next_stage(releases, first)
    result = audit(releases, [first, second])
    assert result['zero_page_stage_count'] == 1
    assert result['all_initial_query_populations_included']
    assert result['queries'][0]['emitted_rows'] == 20
    assert not result['prior_context_consumption_verified']


def test_partial_chain_retains_missing_queries(releases):
    first = material(releases, context.plan(entries(), max_pages=1))
    result = audit(releases, [first])
    assert not result['all_queries_complete_from_initial_start']
    assert [row['disposition'] for row in result['queries']] == [
        'partial_budget_limited', 'not_emitted', 'not_emitted']
    assert [row['remaining_rows'] for row in result['queries']] == [2, 4, 3]


@pytest.mark.parametrize('fault', ['page_bytes', 'receipt_bytes', 'extra_file', 'missing_file', 'pin'])
def test_exact_stage_material_required(releases, fault):
    first = list(material(releases, context.plan(entries(), max_pages=1)))
    if fault == 'page_bytes':
        first[1]['page-001.json'] += b' '
    elif fault == 'receipt_bytes':
        first[1][context.RECEIPT] += b' '
    elif fault == 'extra_file':
        first[1]['extra'] = b'{}'
    elif fault == 'missing_file':
        del first[1]['page-001.json']
    else:
        first[3] = '0' * 64
    with pytest.raises(ValueError):
        audit(releases, [first])


@pytest.mark.parametrize('fault', ['skip_query', 'rewind', 'change_query', 'reorder'])
def test_continuation_cannot_change_exact_unfinished_roster(releases, fault):
    first = material(releases, context.plan(entries(), max_pages=1))
    second = next_stage(releases, first)
    value = deepcopy(second[0])
    if fault == 'skip_query':
        value['queries'].pop()
    elif fault == 'rewind':
        value['queries'][0]['start_cursor'] = None
    elif fault == 'change_query':
        value['queries'][1]['query']['max_rows'] = 2
    else:
        value['queries'].reverse()
    bad = material(releases, value)
    with pytest.raises(ValueError):
        audit(releases, [first, bad])


def test_duplicate_stage_and_extra_stage_after_completion_refused(releases):
    first = material(releases, context.plan(entries(), max_pages=48))
    with pytest.raises(ValueError):
        audit(releases, [first, first])
    extra = material(releases, context.plan(entries(), max_pages=47))
    with pytest.raises(ValueError, match='complete'):
        audit(releases, [first, extra])


def test_no_mutation_and_deterministic_chain_digest(releases):
    first = material(releases, context.plan(entries(), max_pages=1))
    second = next_stage(releases, first)
    saved = deepcopy([first, second])
    result = audit(releases, [first, second])
    assert result == audit(releases, [first, second])
    assert [first, second] == saved
    assert result[chain.PIN] == chain.digest({k: v for k, v in result.items() if k != chain.PIN})
