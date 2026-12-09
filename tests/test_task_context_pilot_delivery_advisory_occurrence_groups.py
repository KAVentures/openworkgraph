"""Pure occurrence-group invariants independent of source filesystem custody."""
from copy import deepcopy
import hashlib

import pytest

from evals.task_context_pilot_delivery_advisory_occurrence_groups import group


def pin(label):
    return hashlib.sha256(label.encode()).hexdigest()


def row(snapshot, ordinal, label, retained_count=1):
    value = {
        'packet_number': 1, 'item_number': 1, 'packet_bytes_sha256': pin('packet'),
        'packet_custody_sha256': pin('custody'), 'original_action_ordinal': 7,
        'original_action_payload_sha256': pin('action'), 'original_flags': {'failure': True},
        'snapshot_number': snapshot, 'status_bundle_sha256': pin(f'bundle-{snapshot}'),
        'status_report_sha256': pin(f'report-{snapshot}'), 'round_number': ordinal,
        'portfolio_state': 'exported', 'retained_round_count': retained_count,
        'intake_bundle_sha256': pin(label) if label else None,
        'comparison_bundle_sha256': pin(label + '-comp') if label else None,
        'comparison_report_sha256': pin(label + '-report') if label else None,
        'declared_member_state_counts': {'returned': 0, 'not_received': 2} if label else None,
        'comparison': {'comparison_state': 'no_returned_advice'} if label else None,
        'raw_private_body': 'must not be copied',
    }
    return value


def yes(value):
    return True


def test_exact_identity_groups_and_reappearance():
    rows = [row(1, 1, 'a', 2), row(1, 2, 'b', 2), row(2, 1, 'b'), row(3, 1, 'a')]
    result = group(rows, yes)
    assert [g['intake_bundle_sha256'] for g in result] == [pin('a'), pin('b')]
    assert [g['total_occurrences_before_filters'] for g in result] == [2, 2]
    assert [[(o['snapshot_number'], o['round_number']) for o in g['occurrences']]
            for g in result] == [[(1, 1), (3, 1)], [(1, 2), (2, 1)]]
    assert 'raw_private_body' not in result[0]
    assert 'raw_private_body' not in result[0]['occurrences'][0]


def test_missing_is_not_zero_return_and_distinct_pins_not_collapsed():
    rows = [row(1, None, None, 0), row(2, 1, 'a'), row(3, 1, 'b'), row(4, None, None, 0)]
    result = group(rows, yes)
    assert len(result) == 3
    assert result[0]['comparison'] is None
    assert result[0]['declared_member_state_counts'] is None
    assert [o['snapshot_number'] for o in result[0]['occurrences']] == [1, 4]
    assert result[1]['comparison'] == result[2]['comparison']
    assert result[1]['intake_bundle_sha256'] != result[2]['intake_bundle_sha256']


def test_filtered_groups_keep_denominator_and_first_observed_order():
    rows = [row(1, 1, 'a', 2), row(1, 2, 'b', 2), row(2, 1, 'b'), row(3, 1, 'a')]
    result = group(rows, lambda r: r['snapshot_number'] >= 2)
    assert [g['intake_bundle_sha256'] for g in result] == [pin('a'), pin('b')]
    assert [g['total_occurrences_before_filters'] for g in result] == [2, 2]
    assert [[o['snapshot_number'] for o in g['occurrences']] for g in result] == [[3], [2]]
    empty = group(rows, lambda r: False)
    assert len(empty) == 2
    assert all(not g['occurrences'] for g in empty)
    assert sum(g['total_occurrences_before_filters'] for g in empty) == 4


def test_no_mutation_and_no_shared_nested_output():
    rows = [row(1, 1, 'a'), row(2, 1, 'a')]
    saved = deepcopy(rows)
    result = group(rows, yes)
    result[0]['comparison']['comparison_state'] = 'changed'
    result[0]['original_flags']['failure'] = False
    assert rows == saved
    assert group(rows, yes) == group(rows, yes)


@pytest.mark.parametrize('fault', [
    'identity', 'flag', 'original_pin', 'snapshot', 'ordinal', 'retained_count',
    'status_pin', 'same_snapshot_meta', 'same_snapshot_pin', 'duplicate_position',
    'reversed_position', 'different_comparison', 'different_comparison_pin',
    'missing_has_comparison', 'missing_has_rounds', 'declared_missing_comparison',
])
def test_invalid_categorical_occurrence(fault):
    rows = [row(1, 1, 'a', 2), row(1, 2, 'b', 2), row(2, 1, 'a')]
    if fault == 'identity':
        rows[1]['item_number'] = 2
    elif fault == 'flag':
        rows[0]['original_flags']['failure'] = 1
    elif fault == 'original_pin':
        rows[0]['packet_bytes_sha256'] = 'invalid'
    elif fault == 'snapshot':
        rows[0]['snapshot_number'] = True
    elif fault == 'ordinal':
        rows[0]['round_number'] = 3
    elif fault == 'retained_count':
        rows[0]['retained_round_count'] = 9
    elif fault == 'status_pin':
        rows[0]['status_report_sha256'] = 'invalid'
    elif fault == 'same_snapshot_meta':
        rows[1]['status_report_sha256'] = pin('other')
    elif fault == 'same_snapshot_pin':
        rows[1] = row(1, 2, 'a', 2)
    elif fault == 'duplicate_position':
        rows[1]['round_number'] = 1
    elif fault == 'reversed_position':
        rows.reverse()
    elif fault == 'different_comparison':
        rows[2]['comparison']['comparison_state'] = 'different'
    elif fault == 'different_comparison_pin':
        rows[2]['comparison_report_sha256'] = pin('different')
    elif fault == 'missing_has_comparison':
        rows = [row(1, None, None, 0)]
        rows[0]['comparison'] = {'invented': True}
    elif fault == 'missing_has_rounds':
        rows = [row(1, None, None, 1)]
    else:
        rows[0]['comparison'] = None
    with pytest.raises(ValueError):
        group(rows, yes)


def test_filter_must_return_boolean():
    with pytest.raises(ValueError):
        group([row(1, 1, 'a')], lambda r: 1)
    with pytest.raises(ValueError):
        group([], None)


def test_empty_population_is_explicit():
    assert group([], yes) == []


def test_maximum_bounded_population():
    rows = [row(snapshot, ordinal, f'round-{ordinal}', 8)
            for snapshot in range(1, 13) for ordinal in range(1, 9)]
    result = group(rows, yes)
    assert len(result) == 8
    assert all(len(g['occurrences']) == 12 for g in result)
    with pytest.raises(ValueError, match='budget exceeded'):
        group([*rows, rows[-1]], yes)
