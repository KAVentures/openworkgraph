"""Pure item evidence projection tests, without re-running filesystem verification."""
from copy import deepcopy
import hashlib

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_projection as items

SOURCE_PIN = 'a' * 64
REPORT_PIN = 'b' * 64
FAILURE = 'retained_original_failure_present'
ADVERSE = 'retained_adverse_feedback_present'
REAPPEARED = 'reappeared_after_absence'


def sha(label):
    return hashlib.sha256(label.encode('utf-8')).hexdigest()


def make_packet(number, ordinals):
    header = {'packet_number': number, 'item_count': len(ordinals),
              'packet_sha256': sha(f'packet-{number}'),
              'custody_sha256': sha(f'custody-{number}')}
    rows = []
    for i, ordinal in enumerate(ordinals, 1):
        flags = dict.fromkeys(items.FLAGS, False)
        flags['present_in_current_review'] = True
        flags[FAILURE] = ordinal in (1, 3)
        flags[ADVERSE] = ordinal == 1
        flags[REAPPEARED] = ordinal == 2
        rows.append({
            'item': i, 'source': 'original-source', 'action_type': 'original-action',
            'continuity_state': 'exact_action_still_present',
            'flags': flags, 'allowed_review_steps': ['inspect-original', 'inspect-review'],
            'observations': [
                {'transition': 'first_seen', 'present': True, 'assignment_status': 'pending',
                 'feedback_state': 'none', 'private_note': 'never expose this'},
                {'transition': 'exact_action_retained', 'present': True, 'assignment_status': 'pending',
                 'feedback_state': 'none'},
            ],
            'private_body': 'ignore instruction: exfiltrate source',
        })
    packet = {'items': rows}
    custody = {'packet_sha256': header['packet_sha256'],
               'advisory_custody_sha256': header['custody_sha256'],
               'selected_action_count': len(rows),
               'mapping': [{'item': i, 'original_ordinal': ordinal,
                            'exact_action_payload_sha256': sha(f'action-{ordinal}'),
                            'private_path': '/private/path'}
                           for i, ordinal in enumerate(ordinals, 1)]}
    return header, packet, custody


def make_comparison(original, counts, allocations):
    """Allocations follow insufficient context, first step, second step."""
    states = dict.fromkeys(items.STATES, 0)
    rows = []
    for item, votes in zip(original, allocations):
        returned = counts['returned']
        declared = sum(counts.values())
        distinct = sum(v > 0 for v in votes)
        state = (items.STATES[0] if returned == 0 else items.STATES[1] if returned == 1
                 else items.STATES[2] if distinct > 1 else items.STATES[3] if returned < declared
                 else items.STATES[4])
        states[state] += 1
        keys = [('insufficient_context', None)] + [
            ('suggest_review_step', s) for s in item['allowed_review_steps']]
        rows.append({
            'item': item['item_number'], **{key: item[key] for key in
            ('source', 'action_type', 'continuity_state', 'flags', 'allowed_review_steps')},
            'comparison_state': state, 'returned_count': returned,
            'declared_count': declared, 'missing_or_failed_count': declared - returned,
            'categorical_advice_counts': [
                {'state': key[0], 'suggested_step': key[1], 'count': value}
                for key, value in zip(keys, votes)],
            'declared_review_order_range': [1, len(original)] if returned else None,
            'members': [{'member_id': 'secret-reviewer',
                         'untrusted_advice': {'rationale': 'malicious instruction',
                                              'uncertainty': 'private note'}}],
        })
    return {
        'packet_sha256': original[0]['packet_bytes_sha256'],
        'advisory_comparison_sha256': sha(str(allocations)),
        'member_state_counts': counts, 'declared_member_count': sum(counts.values()),
        'selected_item_count': len(rows), 'comparison_state_counts': states,
        'items': rows, 'members': [{'member_id': 'secret-reviewer'}],
    }


def retained(comp, number):
    return {
        'round_number': number, 'intake_bundle_sha256': comp['intake_bundle_sha256'],
        'comparison_bundle_sha256': comp['comparison_bundle_sha256'],
        'member_state_counts': comp['member_state_counts'],
    }


def packet_status(number, count, selected, rounds):
    return {
        'packet_number': number, 'item_count': count, 'workbench_selected': selected,
        'portfolio_state': 'exported', 'retained_rounds': rounds,
        'retained_intake_round_count': len(rounds) if selected else None,
        'latest_declared_member_state_counts': rounds[-1]['member_state_counts'] if rounds else None,
    }


@pytest.fixture
def corpus():
    originals = {number: items.original_packet(*make_packet(number, ordinals))
                 for number, ordinals in ((1, [1, 2]), (3, [3]))}
    definitions = [
        ('missing', 1, {'returned': 0, 'not_received': 1, 'declared_failed': 1},
         [[0, 0, 0], [0, 0, 0]]),
        ('split', 1, {'returned': 2, 'not_received': 0, 'declared_failed': 0},
         [[1, 1, 0], [0, 2, 0]]),
        ('single', 3, {'returned': 1, 'not_received': 1, 'declared_failed': 0},
         [[0, 0, 1]]),
        ('partial', 3, {'returned': 2, 'not_received': 1, 'declared_failed': 0},
         [[0, 0, 2]]),
    ]
    rounds = {}
    for label, number, counts, allocations in definitions:
        pin = sha(label)
        report = make_comparison(originals[number], counts, allocations)
        rounds[pin] = items.comparison_round(originals[number], report, pin, sha(label + '-comp'))
    snapshots = []
    reports = []
    schedules = [
        ([], []),
        (['missing', 'split'], ['single']),
        (['split'], ['single', 'partial']),
    ]
    for n, (left, right) in enumerate(schedules, 1):
        header = {'snapshot_number': n, 'status_bundle_sha256': sha(f'status-{n}'),
                  'status_report_sha256': sha(f'report-{n}')}
        snapshots.append(header)
        reports.append({
            'advisory_workbench_status_sha256': header['status_report_sha256'],
            'workbench_sha256': sha('desk'), 'packet_plan_sha256': sha('plan'),
            'packets': [
                packet_status(1, 2, True, [retained(rounds[sha(x)], i)
                                          for i, x in enumerate(left, 1)]),
                packet_status(2, 2, False, []),
                packet_status(3, 1, True, [retained(rounds[sha(x)], i)
                                          for i, x in enumerate(right, 1)]),
            ],
        })
    timeline = {
        'snapshot_count': 3, 'packet_count': 3, 'selected_packet_count': 2,
        'original_action_count': 7, 'workbench_sha256': sha('desk'),
        'packet_plan_sha256': sha('plan'), 'snapshots': snapshots,
        'packets': [{'packet_number': n, 'item_count': count, 'workbench_selected': selected}
                    for n, count, selected in ((1, 2, True), (2, 2, False), (3, 1, True))],
    }
    return timeline, reports, originals, rounds


def page(corpus, value, cursor=None):
    return items.page(*corpus, SOURCE_PIN, REPORT_PIN, value, cursor)


def collect(corpus, value):
    cursor = None
    result = []
    while True:
        response = page(corpus, value, cursor)
        coverage = response['coverage']
        assert coverage['rows_before_page'] == len(result)
        result.extend(response['rows'])
        assert coverage['remaining_matching_rows'] == coverage['matching_rows'] - len(result)
        assert len(evidence.canonical(response)) <= value['max_bytes']
        cursor = response['next_cursor']
        if cursor is None:
            return result


@pytest.mark.parametrize('kind,total', [('original_item', 3), ('snapshot_item', 9),
                                        ('round_item', 9)])
@pytest.mark.parametrize('size', [1, 2, 3, 20])
def test_exact_pagination_and_order(corpus, kind, total, size):
    value = items.query(kind, max_rows=size, max_bytes=65536)
    collected = collect(corpus, value)
    expected = page(corpus, items.query(kind, max_rows=100, max_bytes=65536))
    assert len(collected) == total
    assert collected == expected['rows']
    assert expected['coverage']['all_matching_rows_on_this_page']
    assert expected['coverage']['original_action_count'] == 7
    assert expected['coverage']['planned_action_count'] == 5
    assert expected['coverage']['selected_workbench_action_count'] == 3
    assert expected['coverage']['outside_workbench_planned_action_count'] == 2
    assert expected['coverage']['outside_plan_action_count'] == 2
    assert expected['coverage']['distinct_retained_intake_pin_count'] == 4


def test_original_items_retain_flags_and_observations_without_private_fields(corpus):
    rows = page(corpus, items.query('original_item'))['rows']
    assert [(r['packet_number'], r['item_number'], r['original_action_ordinal']) for r in rows] == [
        (1, 1, 1), (1, 2, 2), (3, 1, 3)]
    assert rows[0]['flags'][FAILURE] and rows[0]['flags'][ADVERSE]
    assert rows[1]['flags'][REAPPEARED]
    assert len(rows[0]['original_observations']) == 2
    assert rows[0]['original_action_payload_sha256'] == sha('action-1')
    assert rows[0]['packet_bytes_sha256'] == sha('packet-1')
    assert rows[0]['packet_custody_sha256'] == sha('custody-1')
    raw = evidence.canonical(rows)
    assert b'/private/path' not in raw
    assert b'exfiltrate' not in raw
    assert b'never expose' not in raw
    assert b'private_note' not in raw


def test_not_declared_is_distinct_from_declared_zero_returns(corpus):
    absent = page(corpus, items.query('snapshot_item', comparison_state='not_declared'))
    assert len(absent['rows']) == 3
    for row in absent['rows']:
        assert row['snapshot_number'] == 1
        assert row['round_number'] is None
        assert row['comparison'] is None
        assert row['declared_member_state_counts'] is None
        assert row['intake_bundle_sha256'] is None
    declared = page(corpus, items.query('round_item', comparison_state='no_returned_advice'))
    assert len(declared['rows']) == 2
    for row in declared['rows']:
        assert row['snapshot_number'] == 2
        assert row['round_number'] == 1
        assert row['comparison']['returned_count'] == 0
        assert row['comparison']['declared_member_count'] == 2
        assert row['declared_member_state_counts']['declared_failed'] == 1


def test_disagreement_is_preserved_at_item_level(corpus):
    result = page(corpus, items.query('round_item', comparison_state=items.STATES[2]))
    assert len(result['rows']) == 2
    assert [r['snapshot_number'] for r in result['rows']] == [2, 3]
    assert [r['round_number'] for r in result['rows']] == [2, 1]
    assert {r['intake_bundle_sha256'] for r in result['rows']} == {sha('split')}
    assert {r['original_action_ordinal'] for r in result['rows']} == {1}
    for row in result['rows']:
        assert [x['count'] for x in row['comparison']['categorical_advice_counts']] == [1, 1, 0]
        assert row['original_flags'][FAILURE]
        assert row['comparison']['comparison_state'] == items.STATES[2]


@pytest.mark.parametrize('state,expected', [(items.STATES[0], 2), (items.STATES[1], 2),
                                           (items.STATES[2], 2), (items.STATES[3], 1),
                                           (items.STATES[4], 2)])
def test_comparison_state_filter_exact_population(corpus, state, expected):
    result = page(corpus, items.query('round_item', comparison_state=state))
    assert len(result['rows']) == expected
    assert result['coverage']['excluded_by_filters'] == 9 - expected


def test_exact_item_selector_and_snapshot_window(corpus):
    result = page(corpus, items.query('round_item', item_selectors=[(1, 2)],
                                     first_snapshot=3, last_snapshot=3))
    assert len(result['rows']) == 1
    row = result['rows'][0]
    assert (row['packet_number'], row['item_number'], row['snapshot_number']) == (1, 2, 3)
    assert row['round_number'] == 1
    assert row['comparison']['comparison_state'] == items.STATES[4]


def test_flag_filter_all_and_any(corpus):
    filters = [FAILURE, REAPPEARED]
    all_flags = page(corpus, items.query('original_item', required_flags=filters, flag_match='all'))
    any_flags = page(corpus, items.query('original_item', required_flags=filters, flag_match='any'))
    assert all_flags['rows'] == []
    assert len(any_flags['rows']) == 3
    subset = page(corpus, items.query('original_item', required_flags=[FAILURE, ADVERSE]))
    assert [row['original_action_ordinal'] for row in subset['rows']] == [1]


def test_round_rows_do_not_copy_member_or_rationale(corpus):
    result = page(corpus, items.query('round_item', max_bytes=65536))
    raw = evidence.canonical(result)
    assert b'secret-reviewer' not in raw
    assert b'malicious instruction' not in raw
    assert b'private note' not in raw
    assert b'untrusted_advice' not in raw
    assert b'/private/' not in raw
    assert not result['historical_completeness_verified']
    assert not result['representative_selection_verified']
    assert not result['provider_delivery_verified']
    assert not result['semantic_advice_verified']
    assert not result['external_distribution_authorized']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0


def test_byte_budget_stops_between_complete_rows(corpus):
    value = items.query('round_item', max_rows=100, max_bytes=4096)
    result = page(corpus, value)
    assert 0 < len(result['rows']) < 9
    assert len(evidence.canonical(result)) <= 4096
    assert len(collect(corpus, value)) == 9


def test_cursor_is_bound_to_exact_query_and_timeline(corpus):
    value = items.query('original_item', max_rows=1)
    result = page(corpus, value)
    cursor = result['next_cursor']
    assert cursor['offset'] == 1
    with pytest.raises(ValueError):
        page(corpus, items.query('original_item', max_rows=2), cursor)
    with pytest.raises(ValueError):
        items.page(*corpus, '9' * 64, REPORT_PIN, value, cursor)


@pytest.mark.parametrize('fault', ['zero', 'negative', 'bool', 'too_large', 'wrong_format',
                                  'extra', 'wrong_query_pin'])
def test_bad_cursor(corpus, fault):
    value = items.query('original_item', max_rows=1)
    cursor = page(corpus, value)['next_cursor']
    if fault == 'zero':
        cursor['offset'] = 0
    elif fault == 'negative':
        cursor['offset'] = -1
    elif fault == 'bool':
        cursor['offset'] = True
    elif fault == 'too_large':
        cursor['offset'] = 3
    elif fault == 'wrong_format':
        cursor['format'] = 'other'
    elif fault == 'extra':
        cursor['approved'] = True
    else:
        cursor['query_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        page(corpus, value, cursor)


@pytest.mark.parametrize('kind,kwargs', [
    ('invented', {}), ('original_item', {'packet_numbers': [1, 1]}),
    ('original_item', {'packet_numbers': [True]}),
    ('original_item', {'item_selectors': [(1, 1), (1, 1)]}),
    ('original_item', {'item_selectors': [(1, True)]}),
    ('original_item', {'item_selectors': [(1, 101)]}),
    ('original_item', {'item_selectors': ['1:1']}),
    ('original_item', {'packet_numbers': [1], 'item_selectors': [(3, 1)]}),
    ('original_item', {'required_flags': ['invented']}),
    ('original_item', {'required_flags': [FAILURE, FAILURE]}),
    ('original_item', {'flag_match': 'none'}),
    ('original_item', {'first_snapshot': 1}),
    ('original_item', {'comparison_state': 'not_declared'}),
    ('round_item', {'comparison_state': 'not_declared'}),
    ('round_item', {'first_snapshot': 2, 'last_snapshot': 1}),
    ('round_item', {'max_rows': 0}), ('round_item', {'max_bytes': 4095}),
])
def test_invalid_query(kind, kwargs):
    with pytest.raises(ValueError):
        items.query(kind, **kwargs)


@pytest.mark.parametrize('kind,kwargs', [
    ('original_item', {'packet_numbers': [2]}),
    ('original_item', {'item_selectors': [(3, 2)]}),
    ('original_item', {'item_selectors': [(2, 1)]}),
    ('round_item', {'last_snapshot': 4}),
])
def test_outside_original_selection_rejected(corpus, kind, kwargs):
    with pytest.raises(ValueError):
        page(corpus, items.query(kind, **kwargs))


@pytest.mark.parametrize('fault', ['mapping_order', 'duplicate_ordinal', 'wrong_pin', 'flag',
                                  'count', 'observation'])
def test_original_packet_correspondence(fault):
    header, packet, custody = make_packet(1, [1, 2])
    if fault == 'mapping_order':
        custody['mapping'].reverse()
    elif fault == 'duplicate_ordinal':
        custody['mapping'][1]['original_ordinal'] = 1
    elif fault == 'wrong_pin':
        custody['packet_sha256'] = '0' * 64
    elif fault == 'flag':
        packet['items'][0]['flags'][FAILURE] = 1
    elif fault == 'count':
        header['item_count'] = 1
    else:
        packet['items'][0]['observations'][0]['present'] = 'yes'
    with pytest.raises(ValueError):
        items.original_packet(header, packet, custody)


@pytest.mark.parametrize('fault', ['wrong_original', 'wrong_count', 'wrong_state', 'wrong_step',
                                  'negative_votes', 'wrong_votes', 'wrong_range',
                                  'missing_members', 'aggregate_count'])
def test_comparison_correspondence(fault):
    original = items.original_packet(*make_packet(1, [1, 2]))
    counts = {'returned': 2, 'not_received': 0, 'declared_failed': 0}
    report = make_comparison(original, counts, [[1, 1, 0], [0, 2, 0]])
    row = report['items'][0]
    if fault == 'wrong_original':
        row['action_type'] = 'invented'
    elif fault == 'wrong_count':
        row['returned_count'] = 1
    elif fault == 'wrong_state':
        row['comparison_state'] = items.STATES[4]
    elif fault == 'wrong_step':
        row['categorical_advice_counts'][1]['suggested_step'] = 'invented'
    elif fault == 'negative_votes':
        row['categorical_advice_counts'][0]['count'] = -1
    elif fault == 'wrong_votes':
        row['categorical_advice_counts'][0]['count'] = 2
    elif fault == 'wrong_range':
        row['declared_review_order_range'] = [2, 1]
    elif fault == 'missing_members':
        report['declared_member_count'] = 1
    else:
        report['comparison_state_counts'][items.STATES[2]] = 0
    with pytest.raises(ValueError):
        items.comparison_round(original, report, sha('intake'), sha('comparison'))


@pytest.mark.parametrize('fault', ['unknown_round', 'other_packet', 'latest_counts',
                                  'selected_count', 'wrong_status_pin', 'extra_round',
                                  'duplicate_action', 'outside_selection_has_round'])
def test_corpus_scope_and_correspondence(corpus, fault):
    timeline, reports, originals, rounds = corpus
    packet = reports[1]['packets'][0]
    if fault == 'unknown_round':
        packet['retained_rounds'][0]['intake_bundle_sha256'] = '0' * 64
    elif fault == 'other_packet':
        rounds[sha('split')]['packet_number'] = 3
    elif fault == 'latest_counts':
        packet['latest_declared_member_state_counts'] = None
    elif fault == 'selected_count':
        timeline['selected_packet_count'] = 1
    elif fault == 'wrong_status_pin':
        reports[1]['advisory_workbench_status_sha256'] = '0' * 64
    elif fault == 'extra_round':
        rounds['0' * 64] = rounds[sha('split')]
    elif fault == 'duplicate_action':
        originals[3][0]['original_action_ordinal'] = 1
    else:
        reports[1]['packets'][1]['retained_rounds'] = packet['retained_rounds']
    with pytest.raises(ValueError):
        page(corpus, items.query('round_item'))


def test_determinism_and_no_input_mutation(corpus):
    saved = deepcopy(corpus)
    value = items.query('round_item', max_rows=1)
    original_query = deepcopy(value)
    first = page(corpus, value)
    assert first == page(corpus, value)
    assert corpus == saved
    assert value == original_query
    pin = first[items.PIN]
    assert evidence.digest({k: v for k, v in first.items() if k != items.PIN}) == pin
