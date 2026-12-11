"""Query pagination never changes frozen trial denominators or verification claims."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_trial_query as query
from test_task_context_pilot_delivery_advisory_trial_matrix import material, p


def source():
    value, observations = material()
    report = matrix.project(value, p(value), observations)
    return value, p(value), report, report[matrix.PIN]


@pytest.mark.parametrize('view', query.VIEWS)
def test_exact_pagination_and_row_order(view):
    args = source()
    value = query.query(view, max_rows=2, max_bytes=4096)
    result = query.page(*args, value)
    rows = []
    while True:
        assert len(query.canonical(result)) <= value['max_bytes']
        assert result['matching_trials_before_page'] == len(rows)
        assert result['frozen_trial_count'] == 8
        assert result['matching_trial_count'] == 8
        rows.extend(result['rows'])
        if result['next_cursor'] is None:
            break
        result = query.page(*args, value, result['next_cursor'])
    assert [row['trial_id'] for row in rows] == [f'v{n:04d}' for n in range(1, 9)]
    assert rows == query.page(*args, query.query(view, max_rows=128, max_bytes=query.MAX_BYTES))['rows']
    assert not result['retained_attempt_sources_reproduced'] and not result['provider_ranking_established']


def test_compact_retains_original_identity_without_approval_or_transport_pin():
    args = source()
    compact = query.page(*args, query.query('compact', max_rows=1))
    full = query.page(*args, query.query('full', max_rows=1))
    row, original = compact['rows'][0], full['rows'][0]
    assert row['client_result_sha256'] == original['client_result_sha256']
    assert row['provider_declared_usage'] == original['provider_declared_usage']
    assert 'approval_sha256' not in row and 'transport_receipt_sha256' not in row
    assert len(query.canonical(compact)) < len(query.canonical(full))


@pytest.mark.parametrize('options,expected', [({'cases': ['c1']}, [1, 2, 3, 4]), ({'arms': ['a2']}, [3, 4, 7, 8]),
    ({'states': ['complete_pinned']}, [1, 2, 3, 6, 8]), ({'replicates': [2]}, [2, 4, 6, 8]),
    ({'cases': ['c2'], 'arms': ['a1'], 'states': ['complete_pinned']}, [6]),
    ({'states': ['empty_attempt_directory']}, [])])
def test_filters_keep_original_denominator(options, expected):
    result = query.page(*source(), query.query(**options))
    assert [row['trial_id'] for row in result['rows']] == [f'v{n:04d}' for n in expected]
    assert result['matching_trial_count'] == len(expected)
    assert result['frozen_trial_count'] == 8
    assert result['excluded_by_filters'] == 8 - len(expected)


@pytest.mark.parametrize('options', [{'cases': ['missing']}, {'arms': ['A1']}, {'replicates': [3]}, {'replicates': [True]},
    {'states': ['invented']}, {'states': ['complete_pinned'] * 2}, {'cases': ['c1'] * 2},
    {'view': 'unknown'}, {'max_rows': 0}, {'max_bytes': 3}, {'max_rows': True}])
def test_invalid_selector_refused(options):
    with pytest.raises(ValueError):
        query.page(*source(), query.query(**options))


@pytest.mark.parametrize('which', ['count', 'row_order', 'row_state', 'summary', 'pairwise', 'authority', 'row_extra', 'digest'])
def test_resigned_corrupt_original_report_refused(which):
    spec, spec_pin, report, pin = source()
    if which == 'count': report['overall']['frozen_trial_count'] -= 1
    elif which == 'row_order': report['trials'][0], report['trials'][1] = report['trials'][1], report['trials'][0]
    elif which == 'row_state': report['trials'][0]['state'] = 'no_retained_attempt'
    elif which == 'summary': report['arms'][0]['pinned_structural_completion_count'] = 1
    elif which == 'pairwise': report['pairwise'][0]['paired_completion_counts']['both_pinned'] = 4
    elif which == 'authority': report['semantic_correctness_verified'] = True
    elif which == 'row_extra': report['trials'][0]['extra'] = 1
    pin = '0' * 64 if which == 'digest' else p({k: v for k, v in report.items() if k != matrix.PIN})
    report[matrix.PIN] = pin
    with pytest.raises(ValueError):
        query.page(spec, spec_pin, report, pin, query.query())


def test_cursor_bound_to_original_report_and_exact_query():
    args = source()
    value = query.query(max_rows=1)
    saved = deepcopy((args, value))
    first = query.page(*args, value)
    cursor = first['next_cursor']
    assert query.page(*args, value, cursor)['rows'][0]['trial_id'] == 'v0002'
    with pytest.raises(ValueError):
        query.page(*args, query.query(max_rows=2), cursor)
    with pytest.raises(ValueError):
        query.page(*args, value, {**cursor, 'trial_report_sha256': '0' * 64})
    with pytest.raises(ValueError):
        query.page(*args, value, {**cursor, 'offset': True})
    assert (args, value) == saved
