"""Bounded lineage query retains original denominators and source-bound continuation."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_query as query


def counts(states, *values):
    result = dict.fromkeys(states, 0)
    for value in values:
        result[value] += 1
    return result


def source():
    accepted, unobserved, absent = query.TASK_STATES[-1], query.TASK_STATES[1], query.TASK_STATES[0]
    versions = []
    for number, state in enumerate((accepted, unobserved), 1):
        versions.append({'version_number': number, 'investigation_plan_sha256': str(number) * 64,
                         'version_evidence_sha256': 'e' * 64 if number == 1 else None,
                         'version_acceptance_sha256': 'f' * 64 if number == 1 else None,
                         'task_count': 1, 'planned_task_progress_counts': counts(query.TASK_STATES[1:], state),
                         'planned_tasks_with_local_acceptance_declared': int(number == 1),
                         'all_planned_tasks_have_local_acceptance_declared': number == 1,
                         'proposal_progress_counts': counts(query.PROPOSAL_STATES, state)})
    tasks = []
    for name, states in (('a', (accepted, unobserved)),):
        rows = []
        for version, state in zip(versions, states):
            n = version['version_number']
            rows.append({'version_number': n, 'investigation_plan_sha256': version['investigation_plan_sha256'],
                         'version_evidence_sha256': version['version_evidence_sha256'],
                         'version_acceptance_sha256': version['version_acceptance_sha256'],
                         'task_sha256': 'a' * 64, 'progress_state': state,
                         'task_evidence_sha256': 'b' * 64 if n == 1 else None,
                         'task_acceptance_sha256': 'c' * 64 if n == 1 else None,
                         'previous_version_local_acceptance_inherited': False, 'execution_authorized': False,
                         'last_earlier_version_with_local_acceptance': 1 if n == 2 else None,
                         'earlier_acceptance_exists_but_current_version_not_accepted': n == 2})
        tasks.append({'task_id': name, 'retained_version_count': 2, 'local_acceptance_declared_version_count': 1,
                      'progress_state_counts': counts(query.TASK_STATES, *states), 'occurrences': rows})
    value = {'format': query.SOURCE_FORMAT, 'version_count': 2, 'versions': versions,
             'latest_version_number': 2, 'latest_version_plan_sha256': '2' * 64,
             'latest_version_all_planned_tasks_have_local_acceptance_declared': False,
             'distinct_task_id_count': 1, 'task_histories': tasks,
             'task_occurrence_progress_counts': counts(query.TASK_STATES, accepted, unobserved),
             'original_proposal_count': 1, 'proposal_histories': [{'proposal_number': 1, 'versions': [
                 {'version_number': n, 'progress_state': state, 'task_ids': ['a'], 'linked_task_count': 1,
                  'linked_accepted_task_count': int(n == 1), 'execution_authorized': False,
                  'original_action_resolved': False} for n, state in enumerate((accepted, unobserved), 1)]}],
             **dict.fromkeys(('prior_evidence_carried_forward', 'prior_acceptance_carried_forward',
                 'actual_task_execution_verified', 'measurement_truth_verified', 'reviewer_identity_verified',
                 'historical_completeness_verified', 'chronological_order_verified', 'business_outcome_verified',
                 'production_deployment_approved', 'execution_authorized', 'external_distribution_authorized'), False),
             'resolved_original_action_count': 0}
    return sign(value)


def sign(value):
    value[query.SOURCE_PIN] = query.digest({key: item for key, item in value.items() if key != query.SOURCE_PIN})
    return value


def page(value, selector, cursor=None):
    return query.page(value, value[query.SOURCE_PIN], selector, cursor)


@pytest.mark.parametrize('kind,count', [('version', 2), ('task_occurrence', 2),
                                        ('proposal_occurrence', 2), ('task_summary', 1)])
def test_exact_population_pagination(kind, count):
    value = source()
    selector = query.query(kind, max_rows=1)
    result = page(value, selector)
    rows = []
    while True:
        assert result['total_rows_before_filters'] == count
        assert result['rows_before_page'] == len(rows)
        assert len(query.canonical(result)) <= selector['max_bytes']
        rows.extend(result['rows'])
        if result['next_cursor'] is None:
            break
        result = page(value, selector, result['next_cursor'])
    assert len(rows) == count
    assert rows == page(value, query.query(kind, max_rows=100))['rows']


def test_latest_version_does_not_inherit_earlier_acceptance():
    result = page(source(), query.query('task_occurrence', latest_only=True,
                                       earlier_acceptance_uninherited_only=True))
    assert result['matching_rows'] == 1
    assert result['total_rows_before_filters'] == 2
    assert result['rows'][0]['version_number'] == 2
    assert result['rows'][0]['progress_state'] == 'evidence_report_not_retained'
    assert not result['prior_acceptance_carried_forward']
    assert not result['execution_authorized']


def test_exact_cursor_and_empty_match():
    value = source()
    first = page(value, query.query('task_occurrence', max_rows=1))
    with pytest.raises(ValueError):
        page(value, query.query('task_occurrence', max_rows=2), first['next_cursor'])
    result = page(value, query.query('task_occurrence', latest_only=True, state='local_acceptance_declared'))
    assert result['matching_rows'] == 0 and result['rows'] == []
    assert result['all_matching_rows_on_this_page'] and result['next_cursor'] is None


@pytest.mark.parametrize('fault', ['bad_count', 'wrong_version', 'wrong_history', 'false_acceptance',
                                  'bad_proposal', 'authority', 'bad_latest', 'wrong_stage_pin'])
def test_resigned_invalid_population_refused(fault):
    value = source()
    row = value['task_histories'][0]['occurrences'][1]
    if fault == 'bad_count':
        value['task_occurrence_progress_counts']['evidence_report_not_retained'] = 0
    elif fault == 'wrong_version':
        row['version_number'] = 1
    elif fault == 'wrong_history':
        row['last_earlier_version_with_local_acceptance'] = None
    elif fault == 'false_acceptance':
        row['previous_version_local_acceptance_inherited'] = True
    elif fault == 'bad_proposal':
        value['proposal_histories'][0]['versions'][0]['linked_accepted_task_count'] = 0
    elif fault == 'authority':
        value['execution_authorized'] = True
    elif fault == 'bad_latest':
        value['latest_version_all_planned_tasks_have_local_acceptance_declared'] = True
    else:
        row['version_evidence_sha256'] = 'e' * 64
    with pytest.raises(ValueError):
        page(sign(value), query.query('task_occurrence'))


@pytest.mark.parametrize('kind,options', [('version', {'task_ids': ['a']}),
    ('task_summary', {'latest_only': True}), ('proposal_occurrence', {'earlier_acceptance_uninherited_only': True}),
    ('task_occurrence', {'versions': [1], 'latest_only': True}), ('task_occurrence', {'max_rows': True}),
    ('task_occurrence', {'task_ids': ['a', 'a']})])
def test_invalid_query_refused(kind, options):
    with pytest.raises(ValueError):
        query.query(kind, **options)


def test_unknown_selector_and_wrong_pin():
    value = source()
    for selector in (query.query('task_occurrence', task_ids=['unknown']), query.query('version', versions=[3]),
                     query.query('proposal_occurrence', proposal_numbers=[2])):
        with pytest.raises(ValueError):
            page(value, selector)
    with pytest.raises(ValueError):
        query.page(value, '0' * 64, query.query('version'))


def test_no_mutation_and_deterministic():
    value = source()
    saved = deepcopy(value)
    selector = query.query('task_occurrence')
    result = page(value, selector)
    assert result == page(value, selector)
    result['rows'][0]['task_id'] = 'other'
    assert value == saved
