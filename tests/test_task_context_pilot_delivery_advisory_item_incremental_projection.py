"""Exact new item transition coverage over a preserved timeline prefix."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_incremental_projection as delta
from test_task_context_pilot_delivery_advisory_item_projection import (
    corpus, sha, retained, FAILURE, REAPPEARED,
)

PINS = (sha('old-bundle'), sha('new-bundle'), sha('old-report'), sha('new-report'))


def prefix(corpus, count):
    timeline, reports, originals, rounds = deepcopy(corpus)
    timeline['snapshot_count'] = count
    timeline['snapshots'] = timeline['snapshots'][:count]
    reports = reports[:count]
    observed = {r['intake_bundle_sha256'] for report in reports for packet in report['packets']
                for r in packet['retained_rounds']}
    return timeline, reports, originals, {pin: row for pin, row in rounds.items() if pin in observed}


@pytest.fixture
def extended(corpus):
    return prefix(corpus, 2), corpus


def page(extended, value, cursor=None):
    return delta.page(*extended, *PINS, value, cursor)


def test_removals_moves_and_first_observation(extended):
    result = page(extended, delta.query())
    assert result['coverage']['original_snapshot_count'] == 2
    assert result['coverage']['extended_snapshot_count'] == 3
    assert result['coverage']['matching_rows'] == 3
    first, second, third = result['rows']
    assert [row['change'] for row in first['round_changes']] == ['removed', 'moved']
    assert first['round_changes'][0]['after'] is None
    assert first['round_changes'][1]['before']['round_number'] == 2
    assert first['round_changes'][1]['after']['round_number'] == 1
    assert first['before_latest_intake_sha256'] == first['after_latest_intake_sha256']
    assert not first['latest_intake_changed']
    assert second['round_change_counts']['removed'] == 1
    assert [row['change'] for row in third['round_changes']] == ['retained', 'first_observed']
    assert third['latest_intake_changed']
    assert result['coverage']['all_item_round_change_counts'] == {
        'first_observed': 1, 'reappeared': 0, 'removed': 2, 'moved': 2, 'retained': 1}
    assert not result['provider_delivery_verified']
    assert not result['semantic_advice_verified']
    assert not result['execution_authorized']
    assert result['exact_original_snapshot_prefix_preserved']


@pytest.mark.parametrize('change,count', [('changed', 3), ('unchanged', 0), ('first_observed', 1),
                                           ('reappeared', 0), ('removed', 2), ('moved', 2),
                                           ('retained', 1), ('missing_both', 0)])
def test_exact_change_filter(extended, change, count):
    result = page(extended, delta.query(change=change))
    assert len(result['rows']) == count
    assert result['coverage']['matching_rows'] == count
    assert result['coverage']['excluded_by_filters'] == 3 - count


def test_reappearance_is_not_new_intake(extended):
    before, after = extended
    after = deepcopy(after)
    timeline, reports, originals, rounds = after
    header = deepcopy(timeline['snapshots'][-1])
    header.update(snapshot_number=4, status_bundle_sha256=sha('four-bundle'),
                  status_report_sha256=sha('four-report'))
    timeline['snapshots'].append(header)
    timeline['snapshot_count'] += 1
    report = deepcopy(reports[-1])
    report['advisory_workbench_status_sha256'] = header['status_report_sha256']
    packet = report['packets'][0]
    packet['retained_rounds'].append(retained(rounds[sha('missing')], 2))
    packet['retained_intake_round_count'] = 2
    packet['latest_declared_member_state_counts'] = packet['retained_rounds'][-1]['member_state_counts']
    reports.append(report)
    result = page((before, after), delta.query(change='reappeared'))
    assert len(result['rows']) == 2
    for row in result['rows']:
        assert row['after_snapshot']['snapshot_number'] == 4
        assert row['round_change_counts']['reappeared'] == 1
        assert row['round_change_counts']['first_observed'] == 0
        assert row['round_changes'][-1]['intake_bundle_sha256'] == sha('missing')


def test_missingness_stays_null(extended):
    before, after = deepcopy(extended)
    timeline, reports, originals, rounds = after
    for packet in reports[-1]['packets']:
        if packet['workbench_selected']:
            packet.update(retained_rounds=[], retained_intake_round_count=0,
                          latest_declared_member_state_counts=None)
    rounds.pop(sha('partial'))
    result = page((before, after), delta.query())
    assert all(row['after_latest_comparison'] is None for row in result['rows'])
    assert all(row['after_latest_intake_sha256'] is None for row in result['rows'])
    assert all(row['round_change_counts']['removed'] >= 1 for row in result['rows'])
    assert all(not row['missing_round_both_snapshots'] for row in result['rows'])


def test_filter_original_identity_and_flags(extended):
    result = page(extended, delta.query(item_selectors=[(1, 1)], required_flags=[FAILURE]))
    assert len(result['rows']) == 1
    assert result['rows'][0]['original_action_ordinal'] == 1
    result = page(extended, delta.query(required_flags=[REAPPEARED]))
    assert [row['original_action_ordinal'] for row in result['rows']] == [2]


def test_bounded_cursor_and_exact_population(extended):
    value = delta.query(max_rows=1, max_bytes=8192)
    cursor = None
    collected = []
    while True:
        result = page(extended, value, cursor)
        assert result['coverage']['rows_before_page'] == len(collected)
        assert len(evidence.canonical(result)) <= value['item_filter']['max_bytes']
        collected.extend(result['rows'])
        cursor = result['next_cursor']
        if cursor is None:
            break
    assert collected == page(extended, delta.query())['rows']


@pytest.mark.parametrize('fault', ['query', 'old_pin', 'new_pin', 'offset', 'boolean', 'extra'])
def test_cursor_bound_to_both_timelines_and_exact_query(extended, fault):
    value = delta.query(max_rows=1)
    cursor = page(extended, value)['next_cursor']
    if fault == 'query':
        value = delta.query(max_rows=2)
    elif fault == 'old_pin':
        cursor['original_timeline_sha256'] = sha('other')
    elif fault == 'new_pin':
        cursor['extended_timeline_sha256'] = sha('other')
    elif fault == 'offset':
        cursor['offset'] = 3
    elif fault == 'boolean':
        cursor['offset'] = True
    else:
        cursor['approved'] = True
    with pytest.raises(ValueError):
        page(extended, value, cursor)


@pytest.mark.parametrize('fault', ['same_length', 'report_prefix', 'snapshot_prefix',
                                  'different_original', 'changed_round'])
def test_strict_prefix_is_required(extended, fault):
    before, after = deepcopy(extended)
    if fault == 'same_length':
        after = deepcopy(before)
    elif fault == 'report_prefix':
        after[1][0]['packets'][0]['portfolio_state'] = 'changed'
    elif fault == 'snapshot_prefix':
        after[0]['snapshots'][0]['status_bundle_sha256'] = sha('different')
    elif fault == 'different_original':
        after[2][1][0]['flags'][FAILURE] = False
    else:
        after[3][sha('split')]['items'][0]['returned_count'] = 1
    with pytest.raises(ValueError):
        page((before, after), delta.query())


def test_no_mutation_and_pin_exact(extended):
    saved = deepcopy(extended)
    result = page(extended, delta.query())
    assert result == page(extended, delta.query())
    assert extended == saved
    assert evidence.digest({k: v for k, v in result.items() if k != delta.PIN}) == result[delta.PIN]
