"""Pure query and pagination tests; source verification is tested separately."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence

PIN = 'a' * 64
REPORT = 'b' * 64


def packet(number, rounds, state='exported', selected=True):
    counts = {'returned': 1, 'not_received': 1, 'declared_failed': 0}
    return {
        'packet_number': number, 'item_count': number,
        'workbench_selected': selected, 'portfolio_state': state,
        'chain_state': 'not_registered', 'declared_human_review_count': 0,
        'retained_intake_round_count': len(rounds) if selected else None,
        'latest_declared_member_state_counts': counts if rounds else None,
        'suggested_local_operation': 'inspect_retained_history' if rounds else 'declare_local_intake_round',
        'retained_rounds': [
            {'round_number': i, 'intake_bundle_sha256': value * 64,
             'comparison_bundle_sha256': 'e' * 64,
             'member_state_counts': counts, 'member_states': ['returned', 'not_received'],
             'declared_complete_return_population': False,
             'private_response': 'do not project'}
            for i, value in enumerate(rounds, 1)],
        'private_path': '/private/path',
    }


@pytest.fixture
def source():
    reports = [
        {'workbench_sha256': 'c' * 64, 'packet_plan_sha256': 'd' * 64,
         'packet_count': 2, 'packets': [packet(1, rounds), packet(2, [], selected=False)]}
        for rounds in ([], ['1', '2'], ['2', '1'])
    ]
    for number, report in enumerate(reports, 1):
        report['advisory_workbench_status_sha256'] = str(number + 3) * 64
    timeline = {
        'workbench_sha256': 'c' * 64, 'packet_plan_sha256': 'd' * 64,
        'snapshot_count': 3, 'packet_count': 2, 'selected_packet_count': 1,
        'snapshots': [
            {'snapshot_number': n, 'status_bundle_sha256': str(n) * 64,
             'status_report_sha256': str(n + 3) * 64}
            for n in range(1, 4)],
        'transitions': [{'continuity_sha256': x * 64} for x in ('7', '8')],
        'packets': [
            {'packet_number': 1, 'item_count': 1, 'workbench_selected': True,
             'adjacent_round_changes': ['appended', 'replaced'],
             'removed_round_observation_counts': [0, 0],
             'reappearing_round_observation_counts': [0, 0],
             'newly_observed_round_pin_counts': [2, 0]},
            {'packet_number': 2, 'item_count': 2, 'workbench_selected': False,
             'adjacent_round_changes': ['not_selected', 'not_selected'],
             'removed_round_observation_counts': None,
             'reappearing_round_observation_counts': None,
             'newly_observed_round_pin_counts': None},
        ],
    }
    return timeline, reports


def page(source, query, cursor=None):
    return evidence.page(*source, PIN, REPORT, query, cursor)


def collect(source, query):
    rows = []
    cursor = None
    while True:
        result = page(source, query, cursor)
        assert result['coverage']['rows_before_page'] == len(rows)
        rows.extend(result['rows'])
        assert len(evidence.canonical(result)) <= query['max_bytes']
        assert result['coverage']['remaining_matching_rows'] == result['coverage']['matching_rows'] - len(rows)
        cursor = result['next_cursor']
        if cursor is None:
            return rows


@pytest.mark.parametrize('kind,total', [('packet', 6), ('transition', 4), ('round', 4)])
@pytest.mark.parametrize('size', [1, 2, 3, 10])
def test_pagination_covers_each_matching_row_once(source, kind, total, size):
    query = evidence.query(kind, max_rows=size)
    rows = collect(source, query)
    whole = page(source, evidence.query(kind, max_rows=100))
    assert len(rows) == total
    assert rows == whole['rows']
    assert whole['coverage']['all_matching_rows_on_this_page']
    assert not whole['historical_completeness_verified']


def test_private_fields_and_member_identities_never_projected(source):
    for kind in evidence.KINDS:
        result = page(source, evidence.query(kind))
        raw = evidence.canonical(result)
        assert b'/private/path' not in raw
        assert b'do not project' not in raw
        assert b'member_states' not in raw
        assert not result['external_distribution_authorized']
        assert not result['execution_authorized']
        assert result['resolved_original_action_count'] == 0


def test_packet_selection_and_null_missingness(source):
    result = page(source, evidence.query('packet', selection='outside_selection'))
    assert result['coverage']['total_rows_before_filters'] == 6
    assert result['coverage']['excluded_by_filters'] == 3
    assert len(result['rows']) == 3
    for row in result['rows']:
        assert row['packet_number'] == 2
        assert row['retained_round_count'] is None
        assert row['latest_member_counts'] is None


def test_declared_zero_and_absent_observation_differ(source):
    rows = page(source, evidence.query('packet', packet_numbers=[1]))['rows']
    assert rows[0]['retained_round_count'] == 0
    assert rows[0]['latest_member_counts'] is None
    assert rows[1]['latest_member_counts']['declared_failed'] == 0


def test_transition_window_contains_both_endpoints(source):
    query = evidence.query('transition', first_snapshot=2, last_snapshot=3)
    rows = page(source, query)['rows']
    assert len(rows) == 2
    assert all(r['before_snapshot_number'] == 2 and r['after_snapshot_number'] == 3 for r in rows)


def test_single_snapshot_has_no_transitions(source):
    result = page(source, evidence.query('transition', first_snapshot=2, last_snapshot=2))
    assert result['rows'] == []
    assert result['coverage']['matching_rows'] == 0
    assert result['coverage']['all_matching_rows_on_this_page']
    assert result['next_cursor'] is None


@pytest.mark.parametrize('change,count', [('changed', 2), ('unchanged', 2),
                                          ('appended', 1), ('replaced', 1), ('truncated', 0)])
def test_change_filters(source, change, count):
    result = page(source, evidence.query('transition', change=change))
    assert len(result['rows']) == count
    assert result['coverage']['excluded_by_filters'] == 4 - count


def test_rounds_repeated_across_snapshots_are_not_deduplicated(source):
    rows = page(source, evidence.query('round'))['rows']
    assert [r['snapshot_number'] for r in rows] == [2, 2, 3, 3]
    assert [r['round_number'] for r in rows] == [1, 2, 1, 2]
    assert len({r['intake_bundle_sha256'] for r in rows}) == 2


def test_byte_budget_stops_between_rows(source):
    query = evidence.query('transition', max_bytes=4096, max_rows=100)
    result = page(source, query)
    assert 0 < len(result['rows']) < 4
    assert len(evidence.canonical(result)) <= 4096
    assert len(collect(source, query)) == 4


def test_cursor_is_bound_to_exact_query_and_timeline(source):
    query = evidence.query('packet', max_rows=1)
    cursor = page(source, query)['next_cursor']
    assert cursor is not None
    with pytest.raises(ValueError):
        page(source, evidence.query('packet', max_rows=2), cursor)
    with pytest.raises(ValueError):
        evidence.page(*source, '9' * 64, REPORT, query, cursor)


@pytest.mark.parametrize('fault', ['zero', 'end', 'negative', 'bool', 'extra', 'format', 'pin'])
def test_bad_cursors(source, fault):
    query = evidence.query('packet', max_rows=1)
    cursor = page(source, query)['next_cursor']
    if fault == 'zero':
        cursor['offset'] = 0
    elif fault == 'end':
        cursor['offset'] = 6
    elif fault == 'negative':
        cursor['offset'] = -1
    elif fault == 'bool':
        cursor['offset'] = True
    elif fault == 'extra':
        cursor['authorization'] = True
    elif fault == 'format':
        cursor['format'] = 'other'
    else:
        cursor['query_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        page(source, query, cursor)


@pytest.mark.parametrize('kwargs', [
    {'packet_numbers': [1, 1]}, {'packet_numbers': [0]}, {'packet_numbers': [True]},
    {'packet_numbers': [13]}, {'first_snapshot': 3, 'last_snapshot': 2},
    {'first_snapshot': True}, {'last_snapshot': 13}, {'selection': 'unknown'},
    {'change': 'changed'}, {'max_rows': 0}, {'max_rows': 101},
    {'max_bytes': 4095}, {'max_bytes': 128 * 1024 + 1},
])
def test_invalid_query(kwargs):
    with pytest.raises(ValueError):
        evidence.query('packet', **kwargs)


@pytest.mark.parametrize('kwargs', [{'packet_numbers': [3]}, {'last_snapshot': 4},
                                     {'first_snapshot': 4}])
def test_scope_not_in_verified_population(source, kwargs):
    with pytest.raises(ValueError):
        page(source, evidence.query('packet', **kwargs))


def test_page_pin_covers_exact_projection(source):
    result = page(source, evidence.query('packet'))
    expected = result.pop(evidence.PIN)
    assert evidence.digest(result) == expected
    result['rows'][0]['item_count'] += 1
    assert evidence.digest(result) != expected


def test_determinism_and_no_input_mutation(source):
    original = deepcopy(source)
    query = evidence.query('round', max_rows=1)
    copied = deepcopy(query)
    assert page(source, query) == page(source, query)
    assert original == source
    assert copied == query


@pytest.mark.parametrize('fault', ['packet', 'workbench', 'plan', 'header', 'count'])
def test_source_scope_mismatch(source, fault):
    timeline, reports = source
    if fault == 'packet':
        reports[1]['packets'][0]['item_count'] = 99
    elif fault == 'workbench':
        reports[1]['workbench_sha256'] = '0' * 64
    elif fault == 'plan':
        reports[1]['packet_plan_sha256'] = '0' * 64
    elif fault == 'header':
        timeline['snapshots'][0]['snapshot_number'] = 2
    else:
        reports.pop()
    with pytest.raises(ValueError):
        page(source, evidence.query('packet'))
