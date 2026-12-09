"""Bounded release query preserves original case population and exact cursors."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from evals import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from test_task_context_pilot_delivery_advisory_investigation_cohort import roster
from test_task_context_pilot_delivery_advisory_investigation_cohort_release_history import run


@pytest.fixture
def releases(roster):
    spec, sources = roster
    lost = {key: value for key, value in sources.items() if key != 'a'}
    return run(spec, [{}, sources, lost, sources])


def page(report, value, cursor=None):
    return query.page(report, report[history.PIN], value, cursor)


@pytest.mark.parametrize('kind,count', [('release', 4), ('group_release', 4),
                                        ('case_release', 20), ('case_transition', 15)])
def test_exact_population_and_paginated_order(releases, kind, count):
    value = query.query(kind, max_rows=2)
    result = page(releases, value)
    collected = []
    while True:
        assert result['coverage']['total_rows_before_filters'] == count
        assert result['coverage']['rows_before_page'] == len(collected)
        assert len(query.canonical(result)) <= value['max_bytes']
        collected.extend(result['rows'])
        if result['next_cursor'] is None:
            break
        result = page(releases, value, result['next_cursor'])
    assert len(collected) == count
    assert collected == page(releases, query.query(kind, max_rows=100, max_bytes=131072))['rows']


def test_loss_filter_is_bound_to_transition_destination(releases):
    value = query.query('case_transition', case_ids=['a'], first_release=3, last_release=3,
                        change='report_no_longer_retained')
    result = page(releases, value)
    assert result['coverage']['matching_rows'] == 1
    assert result['coverage']['total_rows_before_filters'] == 15
    assert result['rows'][0]['from_release_number'] == 2
    assert result['rows'][0]['to_release_number'] == 3
    assert not result['execution_authorized']
    assert not result['causal_effect_established']


def test_missing_case_remains_explicit(releases):
    result = page(releases, query.query('case_release', case_ids=['e']))
    assert len(result['rows']) == 4
    assert all(row['outcome_report_sha256'] is None and row['directional_improvement'] is None
               for row in result['rows'])


def test_cursor_rejects_changed_query_or_source(releases, roster):
    value = query.query('case_release', max_rows=1)
    cursor = page(releases, value)['next_cursor']
    with pytest.raises(ValueError):
        page(releases, query.query('case_release', max_rows=2), cursor)
    spec, sources = roster
    other = run(spec, [{}, sources])
    with pytest.raises(ValueError):
        page(other, value, cursor)


@pytest.mark.parametrize('kwargs', [{'max_rows': True}, {'max_bytes': 4095},
                                   {'case_ids': ['a', 'a']}, {'first_release': 4, 'last_release': 2},
                                   {'change': 'report_first_retained'}])
def test_bad_query(kwargs):
    with pytest.raises(ValueError):
        query.query('case_release', **kwargs)


def test_unknown_selectors_and_out_of_range(releases):
    for value in (query.query('case_release', case_ids=['unknown']),
                  query.query('group_release', group_ids=['unknown']),
                  query.query('release', last_release=5)):
        with pytest.raises(ValueError):
            page(releases, value)


def test_empty_selection_remains_complete(releases):
    result = page(releases, query.query('case_transition', case_ids=['e'],
                                        change='report_first_retained'))
    assert result['rows'] == []
    assert result['coverage']['all_matching_rows_on_this_page']
    assert result['next_cursor'] is None


def test_output_mutation_does_not_change_source(releases):
    before = deepcopy(releases)
    value = query.query('case_release')
    result = page(releases, value)
    result['rows'][0]['case_id'] = 'altered'
    result['query']['max_rows'] = 1
    assert releases == before and value['max_rows'] == 20
    assert page(releases, value) == page(before, value)
