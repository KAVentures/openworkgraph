"""Fast deterministic checks for timeline observation math without filesystem fixtures."""
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline


def packet(number, pins, selected=True):
    return {
        'packet_number': number,
        'item_count': 1,
        'workbench_selected': selected,
        'portfolio_state': 'exported',
        'chain_state': 'not_registered',
        'suggested_local_operation': 'inspect_retained_history',
        'declared_human_review_count': 0,
        'retained_intake_round_count': len(pins) if selected else None,
        'latest_declared_member_state_counts': None,
        'retained_rounds': [{'intake_bundle_sha256': pin} for pin in pins],
    }


def test_equal_endpoints_cannot_erase_intermediate_loss():
    reports = [{'packets': [packet(1, pins), packet(2, [], False)]}
               for pins in (['a', 'b'], [], ['a', 'b'])]
    transitions = [{'packets': [{'round_change': change}, {'round_change': 'not_selected'}]}
                   for change in ('truncated', 'appended')]
    selected, omitted = timeline._packet_series(reports, transitions)
    assert selected['retained_round_counts'] == [2, 0, 2]
    assert selected['distinct_observed_round_pin_count'] == 2
    assert selected['removed_round_observation_counts'] == [2, 0]
    assert selected['reappearing_round_observation_counts'] == [0, 2]
    assert selected['newly_observed_round_pin_counts'] == [0, 0]
    assert selected['declared_round_prefix_preserved'] is False
    assert selected['latest_declared_member_counts'] == [None, None, None]
    assert omitted['retained_round_counts'] == [None, None, None]
    assert omitted['distinct_observed_round_pin_count'] is None
    assert omitted['removed_round_observation_counts'] is None
    assert omitted['reappearing_round_observation_counts'] is None
    assert omitted['newly_observed_round_pin_counts'] is None
    assert omitted['declared_round_prefix_preserved'] is None


def test_new_pin_and_reappearing_pin_are_distinct_observations():
    reports = [{'packets': [packet(1, pins)]}
               for pins in (['a'], ['b'], ['a', 'b', 'c'])]
    transitions = [{'packets': [{'round_change': 'replaced'}]} for _ in range(2)]
    result = timeline._packet_series(reports, transitions)[0]
    assert result['distinct_observed_round_pin_count'] == 3
    assert result['removed_round_observation_counts'] == [1, 0]
    assert result['reappearing_round_observation_counts'] == [0, 1]
    assert result['newly_observed_round_pin_counts'] == [1, 1]
    assert result['portfolio_state_change_count'] == 0
    assert result['chain_state_change_count'] == 0
