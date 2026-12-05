"""Private transition retrieval preserves exact scope and population boundaries."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger as ledger
from evals import task_context_pilot_delivery_advisory_investigation_lineage_ledger_query as query
from test_task_context_pilot_delivery_advisory_investigation_lineage_ledger import chain
from test_task_context_pilot_delivery_advisory_investigation_lineage_revision_session import signed


def source():
    return ledger.project(*chain())


def page(report, value, cursor=None):
    return query.page(report, report[ledger.PIN], value, cursor)


@pytest.mark.parametrize('view', query.VIEWS)
def test_complete_row_pagination(view):
    report = source()
    value = query.query(view, max_rows=1)
    first = page(report, value)
    result = first
    rows = []
    while True:
        assert len(query.canonical(result)) <= value['max_bytes']
        assert result['rows_before_page'] == len(rows)
        rows.extend(result['rows'])
        if result['next_cursor'] is None:
            break
        result = page(report, value, result['next_cursor'])
    assert rows == page(report, query.query(view, max_rows=64))['rows']
    assert first['total_transitions_before_filters'] == 3
    assert [row['transition_number'] for row in rows] == [1, 2, 3]
    assert not first['historical_completeness_verified'] and not first['execution_authorized']


def test_compact_projection_retains_exact_transition_identity():
    report = source()
    full = page(report, query.query('transition'))
    compact = page(report, query.query())
    assert len(query.canonical(compact)) < len(query.canonical(full))
    for left, right in zip(full['rows'], compact['rows']):
        assert right['receipt_sha256'] == left['receipt_sha256']
        assert right['previous']['scope_sha256'] == left['previous']['scope_sha256']
        assert right['current']['progress_sha256'] == left['current']['progress_sha256']
        assert right['current']['local_acceptance_count'] == left['current']['local_acceptance_count']


@pytest.mark.parametrize('filter_name,ordinals', [('all', [1, 2, 3]), ('acceptance_gained', [2]),
    ('acceptance_lost', []), ('earlier_acceptance_preserved', [3]), ('no_acceptance_change', [1])])
def test_acceptance_filters(filter_name, ordinals):
    result = page(source(), query.query(acceptance_filter=filter_name))
    assert [row['transition_number'] for row in result['rows']] == ordinals
    assert result['matching_transitions'] == len(ordinals)
    assert result['excluded_by_filters'] == 3 - len(ordinals)


def test_kind_and_current_version_filters():
    result = page(source(), query.query(kinds=['plan_extension'], versions=[3]))
    assert [row['transition_number'] for row in result['rows']] == [3]
    assert page(source(), query.query(kinds=['plan_extension'], versions=[2]))['matching_transitions'] == 0
    with pytest.raises(ValueError):
        page(source(), query.query(versions=[4]))


@pytest.mark.parametrize('fault', ['wrong_count', 'wrong_kind', 'wrong_link', 'wrong_summary', 'authority', 'false_history',
                                   'wrong_gain', 'wrong_reset', 'wrong_current', 'wrong_denominator', 'duplicate_receipt'])
def test_re_signed_corrupt_ledger_refused(fault):
    report = source()
    first, second, third = report['transitions']
    if fault == 'wrong_count': report['transition_count'] = 2
    elif fault == 'wrong_kind': first['kind'] = 'plan_extension'
    elif fault == 'wrong_link': second['previous']['scope_sha256'] = '0' * 64
    elif fault == 'wrong_summary': first['current']['task_progress_counts'][ledger.STATES[0]] = 1
    elif fault == 'authority': report['execution_authorized'] = True
    elif fault == 'false_history': report['historical_completeness_verified'] = True
    elif fault == 'wrong_gain': second['local_acceptance_newly_declared_count'] = 0
    elif fault == 'wrong_reset': third['prior_version_local_acceptance_count_at_extension'] = 0
    elif fault == 'wrong_current': report['current'] = deepcopy(report['initial'])
    elif fault == 'wrong_denominator': report['local_acceptance_gain_occurrences'] = 0
    else: third['receipt_sha256'] = first['receipt_sha256']
    report, pin = signed(report, ledger.PIN)
    with pytest.raises(ValueError):
        query.page(report, pin, query.query())


@pytest.mark.parametrize('options', [{'view': 'unknown'}, {'kinds': ['unknown']}, {'kinds': ['evidence_revision'] * 2},
    {'versions': [True]}, {'versions': [2, 2]}, {'max_rows': 0}, {'max_rows': True}, {'max_bytes': 3},
    {'acceptance_filter': 'unknown'}])
def test_invalid_query_refused(options):
    with pytest.raises(ValueError):
        query.query(**options)


def test_cursor_bound_to_source_and_query_and_no_mutation():
    report = source()
    value = query.query(max_rows=1)
    before = deepcopy((report, value))
    first = page(report, value)
    cursor = first['next_cursor']
    assert first == page(report, value)
    with pytest.raises(ValueError):
        page(report, query.query(max_rows=2), cursor)
    wrong = {**cursor, 'ledger_sha256': '0' * 64}
    with pytest.raises(ValueError):
        page(report, value, wrong)
    with pytest.raises(ValueError):
        page(report, value, {**cursor, 'offset': True})
    assert (report, value) == before


def test_repeated_progress_is_queryable_and_recurrence_is_reconciled():
    from test_task_context_pilot_delivery_advisory_investigation_lineage_ledger import repeated_progress_chain
    report = ledger.project(*repeated_progress_chain())
    result = page(report, query.query(acceptance_filter='acceptance_gained'))
    assert [row['transition_number'] for row in result['rows']] == [2, 4]
    assert result['rows'][-1]['previous_occurrence_of_current_progress'] == 2
    report['transitions'][-1]['previous_occurrence_of_current_progress'] = None
    report, pin = signed(report, ledger.PIN)
    with pytest.raises(ValueError):
        query.page(report, pin, query.query())
