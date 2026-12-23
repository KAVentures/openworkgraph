"""Follow-up retrieval preserves separate fact, proposal, task and edge denominators."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_release_followup_coverage as coverage
from evals import task_context_pilot_delivery_advisory_investigation_release_followup_query as query
from test_task_context_pilot_delivery_advisory_investigation_release_followup_coverage import (
    reviewed_facts, plan, shared_task, evidence, accepted,
)
from test_task_context_pilot_delivery_advisory_investigation_release_handoff import selected
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_query import releases
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster


@pytest.fixture
def report(reviewed_facts):
    plan_source = plan(reviewed_facts, [shared_task()])
    return coverage.project(*reviewed_facts, *plan_source)


def page(report, value, cursor=None):
    return query.page(report, report[coverage.PIN], value, cursor)


@pytest.mark.parametrize('kind,count', [('fact', 4), ('proposal', 3), ('task', 1),
                                        ('fact_proposal', 4), ('proposal_task', 2), ('fact_task', 2)])
def test_exact_pagination_and_distinct_population(report, kind, count):
    value = query.query(kind, max_rows=1)
    result = page(report, value)
    collected = []
    while True:
        assert result['coverage']['total_rows_before_filters'] == count
        assert result['coverage']['rows_before_page'] == len(collected)
        assert len(query.canonical(result)) <= value['max_bytes']
        collected.extend(result['rows'])
        if result['next_cursor'] is None:
            break
        result = page(report, value, result['next_cursor'])
    assert len(collected) == count
    assert collected == page(report, query.query(kind, max_rows=100))['rows']


def test_unreferenced_facts_are_retrievable(report):
    result = page(report, query.query('fact', state='unreferenced_by_returned_advice'))
    assert result['coverage']['selected_fact_count'] == 4
    assert result['coverage']['matching_rows'] == 1
    assert result['rows'][0]['reference'] == 'r004'
    assert result['rows'][0]['linked_proposal_count'] == 0
    assert not result['execution_authorized']


def test_overlapping_proposals_do_not_duplicate_fact_task_edges(report):
    result = page(report, query.query('fact_task', references=['r002']))
    assert result['coverage']['matching_rows'] == 1
    assert result['rows'][0]['task_id'] == 'followup'
    other = page(report, query.query('fact_proposal', references=['r002']))
    assert [row['proposal_number'] for row in other['rows']] == [1, 2]


def test_filter_exact_proposal_task_relationship(report):
    result = page(report, query.query('proposal_task', proposal_numbers=[2], task_ids=['followup']))
    assert result['coverage']['matching_rows'] == 1
    assert result['rows'][0]['proposal_number'] == 2


def test_cursor_refuses_different_query_and_source(report, reviewed_facts):
    value = query.query('fact', max_rows=1)
    cursor = page(report, value)['next_cursor']
    with pytest.raises(ValueError):
        page(report, query.query('fact', max_rows=2), cursor)
    p = plan(reviewed_facts, [shared_task()])
    other = coverage.project(*reviewed_facts, *p, *evidence(p))
    with pytest.raises(ValueError):
        page(other, value, cursor)


@pytest.mark.parametrize('fault', ['wrong_pin', 'bad_edge_count', 'changed_proposal_links',
                                  'bad_fact_links', 'changed_task_links', 'authority'])
def test_resigned_invalid_population_refused(report, fault):
    report = deepcopy(report)
    if fault == 'wrong_pin':
        with pytest.raises(ValueError):
            query.page(report, '0' * 64, query.query('fact'))
        return
    if fault == 'bad_edge_count':
        report['fact_task_edge_count'] += 1
    elif fault == 'changed_proposal_links':
        report['proposals'][0]['task_ids'] = []
    elif fault == 'bad_fact_links':
        report['facts'][0]['linked_proposal_numbers'] = []
    elif fault == 'changed_task_links':
        report['tasks'][0]['proposal_numbers'] = [1]
    else:
        report['execution_authorized'] = True
    report[coverage.PIN] = coverage.digest({k: v for k, v in report.items() if k != coverage.PIN})
    with pytest.raises(ValueError):
        page(report, query.query('fact'))


@pytest.mark.parametrize('kind,kwargs', [
    ('task', {'references': ['r001']}), ('fact_task', {'proposal_numbers': [1]}),
    ('fact', {'task_ids': ['followup']}), ('task', {'state': 'followup_evidence_unobserved'}),
    ('fact', {'max_rows': True}), ('fact', {'references': ['r001', 'r001']}),
])
def test_bad_query_refused(kind, kwargs):
    with pytest.raises(ValueError):
        query.query(kind, **kwargs)


def test_unknown_selectors_and_empty_match(report):
    with pytest.raises(ValueError):
        page(report, query.query('fact', references=['r064']))
    result = page(report, query.query('fact', references=['r004'],
                                      state='followup_evidence_unobserved'))
    assert result['rows'] == []
    assert result['next_cursor'] is None
    assert result['coverage']['all_matching_rows_on_this_page']


def test_page_deterministic_without_source_mutation(report):
    saved = deepcopy(report)
    value = query.query('fact')
    result = page(report, value)
    assert result == page(report, value)
    result['rows'][0]['reference'] = 'altered'
    assert report == saved
