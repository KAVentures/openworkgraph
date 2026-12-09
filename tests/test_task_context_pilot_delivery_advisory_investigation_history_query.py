"""Exact bounded investigation history query coverage and cursor binding."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_history as history
from evals import task_context_pilot_delivery_advisory_investigation_history_query as query
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed
from test_task_context_pilot_delivery_advisory_investigation_evidence import planned
from test_task_context_pilot_delivery_advisory_investigation_history import sequence, run


@pytest.fixture
def report(planned, sequence):
    return run(planned, sequence)


def page(report, value, cursor=None):
    return query.page(report, report[history.PIN], value, cursor)


@pytest.mark.parametrize('kind,count', [
    ('snapshot_transition', 6), ('task_snapshot', 14), ('task_transition', 12),
    ('artifact_transition', 12), ('criterion_transition', 12),
])
def test_exact_population_pagination(report, kind, count):
    value = query.query(kind, max_rows=1)
    cursor = None
    rows = []
    while True:
        result = page(report, value, cursor)
        coverage = result['coverage']
        assert coverage['matching_rows'] == coverage['total_rows_before_filters'] == count
        assert coverage['rows_before_page'] == len(rows)
        assert len(query.canonical(result)) <= value['max_bytes']
        rows.extend(result['rows'])
        cursor = result['next_cursor']
        if cursor is None:
            break
    assert len(rows) == count
    assert rows == page(report, query.query(kind, max_bytes=query.MAX_BYTES))['rows']
    assert not result['historical_completeness_verified']


def test_task_transition_omits_raw_nested_slot_rows(report):
    result = page(report, query.query('task_transition', task_ids=['first']))
    assert len(result['rows']) == 6
    row = result['rows'][0]
    assert 'artifact_changes' not in row and 'criterion_changes' not in row
    assert row['artifact_change_counts']['first_retained'] == 1
    assert row['evidence_change'] == 'criteria_now_declared_met'


def test_artifact_history_filter_preserves_missing_report_gap(report):
    value = query.query('artifact_transition', task_ids=['first'],
                        slot_change='observed_retained_after_gap')
    result = page(report, value)
    assert len(result['rows']) == 1
    row = result['rows'][0]
    assert row['before'] is None
    assert row['after']['state'] == 'retained'
    assert row['after_digest_previously_observed_in_slot']
    assert row['after_snapshot_number'] == 5


def test_threshold_regression_and_dependency_regression_filters(report):
    value = query.query('criterion_transition', evidence_change='criteria_no_longer_declared_met',
                        slot_change='threshold_regressed')
    result = page(report, value)
    assert len(result['rows']) == 1
    assert result['rows'][0]['task_id'] == 'first'
    assert result['rows'][0]['before']['declared_observed_value'] == 0
    assert result['rows'][0]['after']['declared_observed_value'] == 1


def test_transition_window_refers_to_after_snapshot(report):
    result = page(report, query.query('artifact_transition', first_snapshot=3, last_snapshot=3))
    assert len(result['rows']) == 2
    assert all(row['before_snapshot_number'] == 2 and row['after_snapshot_number'] == 3
               for row in result['rows'])
    snapshots = page(report, query.query('task_snapshot', first_snapshot=1, last_snapshot=1))
    assert len(snapshots['rows']) == 2
    assert snapshots['rows'][0]['snapshot_number'] == 1


def test_explicit_empty_matching_population(report):
    value = query.query('artifact_transition', task_ids=['first'],
                        slot_change='replaced_with_previously_retained_bytes')
    result = page(report, value)
    assert result['rows'] == []
    assert result['next_cursor'] is None
    assert result['coverage']['matching_rows'] == 0


@pytest.mark.parametrize('kwargs', [
    {'task_ids': ['unknown']}, {'proposal_numbers': [2]}, {'slot_ids': ['missing']},
    {'first_snapshot': 1}, {'last_snapshot': 12}, {'first_snapshot': 5, 'last_snapshot': 4},
    {'max_rows': True}, {'max_bytes': 4095}, {'slot_change': 'approve'},
])
def test_invalid_scope_refused(report, kwargs):
    with pytest.raises(ValueError):
        page(report, query.query('artifact_transition', **kwargs))


@pytest.mark.parametrize('kind,kwargs', [
    ('snapshot_transition', {'task_ids': ['first']}),
    ('task_snapshot', {'slot_change': 'missing_both'}),
    ('task_snapshot', {'evidence_change': 'changed_task_evidence'}),
    ('task_transition', {'slot_ids': ['result']}),
    ('criterion_transition', {'slot_change': 'removed_declared'}),
])
def test_irrelevant_filters_refused(kind, kwargs):
    with pytest.raises(ValueError):
        query.query(kind, **kwargs)


def test_cursor_bound_to_source_query_and_matching_population(report):
    value = query.query('artifact_transition', max_rows=1)
    first = page(report, value)
    cursor = first['next_cursor']
    with pytest.raises(ValueError):
        page(report, query.query('artifact_transition', max_rows=2), cursor)
    changed = deepcopy(report)
    changed['snapshots'][0]['snapshot_id'] = 'renamed'
    changed[history.PIN] = history.digest({k: v for k, v in changed.items() if k != history.PIN})
    with pytest.raises(ValueError):
        page(changed, value, cursor)
    with pytest.raises(ValueError):
        page(report, value, {**cursor, 'offset': 12})
    with pytest.raises(ValueError):
        page(report, value, {**cursor, 'offset': True})


def test_resigned_transition_population_mismatch_refused(report):
    changed = deepcopy(report)
    changed['task_histories'][0]['transitions'][0]['artifact_change_counts']['first_retained'] += 1
    changed[history.PIN] = history.digest({k: v for k, v in changed.items() if k != history.PIN})
    with pytest.raises(ValueError):
        page(changed, query.query('artifact_transition'))


def test_exact_digest_and_no_input_mutation(report):
    value = query.query('task_snapshot')
    saved = deepcopy((report, value))
    result = page(report, value)
    assert result == page(report, value)
    assert (report, value) == saved
    assert result[query.PIN] == query.digest({k: v for k, v in result.items() if k != query.PIN})
    assert not result['execution_authorized']
    assert not result['measurement_truth_verified']
