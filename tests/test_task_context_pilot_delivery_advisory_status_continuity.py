"""Compare independently retained workbench status without inferring outcomes."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_status_continuity as continuity
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from evals import task_context_collector as collector
from evals import task_context_pilot_workspace as ws


def pin(path, value):
    """Create new fixture indexes privately; retain permissions for deliberate tampering."""
    raw = ws.json_bytes(value)
    if path.exists():
        path.write_bytes(raw)
    else:
        collector.save(path, raw)
    return collector.sha(raw)


def make_snapshot(common, destination):
    digest = status.preview(*common, confirmed=True)[status.PIN]
    status.export(*common, destination, digest, confirmed=True)
    return (*common[5:], destination, digest)


@pytest.fixture
def snapshots(rounds, tmp_path):
    common, value, _ = rounds
    before_value = deepcopy(value)
    before_value['packets'][0]['rounds'] = []
    before_index = tmp_path / 'before-index.json'
    before_pin = pin(before_index, before_value)
    before_common = (*common[:-2], before_index, before_pin)
    left = make_snapshot(before_common, tmp_path / 'before-snapshot')
    right = make_snapshot(common, tmp_path / 'after-snapshot')
    return common[:5], left, right


def test_verified_append(snapshots):
    common, left, right = snapshots
    result = continuity.compare(common, left, right, confirmed=True)
    assert result['round_change_counts']['appended'] == 1
    assert result['round_change_counts']['unchanged'] == 1
    assert result['retained_round_observation_delta'] == 2
    assert result['declared_round_prefix_preserved']
    first, second = result['packets']
    assert first['before_retained_round_count'] == 0
    assert first['after_retained_round_count'] == 2
    assert first['latest_member_count_delta'] is None
    assert len(first['after_only_round_pins']) == 2
    assert second['round_change'] == 'unchanged'
    assert not result['historical_completeness_verified']
    assert not result['chronology_independently_verified']
    assert not result['provider_delivery_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    assert continuity.compare(common, left, right, confirmed=True) == result


def test_truncated_snapshot_does_not_infer_failed_delivery(snapshots):
    common, left, right = snapshots
    result = continuity.compare(common, right, left, confirmed=True)
    assert result['round_change_counts']['truncated'] == 1
    assert not result['declared_round_prefix_preserved']
    assert result['retained_round_observation_delta'] == -2
    assert len(result['packets'][0]['before_only_round_pins']) == 2
    assert result['packets'][0]['latest_member_count_delta'] is None
    assert not result['provider_delivery_verified']


def test_identical_snapshots(snapshots):
    common, left, _ = snapshots
    result = continuity.compare(common, left, left, confirmed=True)
    assert result['round_change_counts']['unchanged'] == 2
    assert result['retained_round_observation_delta'] == 0
    assert all(v == 0 for v in result['action_state_count_delta'].values())


@pytest.mark.parametrize('which', ['before', 'after'])
def test_bad_bundle_pin(snapshots, which):
    common, left, right = snapshots
    if which == 'before':
        left = (*left[:-1], '0' * 64)
    else:
        right = (*right[:-1], '0' * 64)
    with pytest.raises(ValueError):
        continuity.compare(common, left, right, confirmed=True)


@pytest.mark.parametrize('name', status.FILES)
def test_saved_bundle_tamper(snapshots, name):
    common, left, right = snapshots
    path = right[-2] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        continuity.compare(common, left, right, confirmed=True)


def test_confirmation_required(snapshots):
    with pytest.raises(ValueError):
        continuity.compare(*snapshots)


@pytest.mark.parametrize('before,after,selected,expected,prefix', [
    ([], [], True, 'unchanged', 0),
    ([], [1], True, 'appended', 0),
    ([1], [1, 2], True, 'appended', 1),
    ([1, 2], [1], True, 'truncated', 1),
    ([1, 2], [1, 3], True, 'replaced', 1),
    ([1, 2], [2, 1], True, 'replaced', 0),
    ([1], [2, 3], True, 'replaced', 0),
    ([1, 2], [3], True, 'replaced', 0),
    ([], [], False, 'not_selected', 0),
])
def test_round_change(before, after, selected, expected, prefix):
    assert continuity._round_change(before, after, selected) == expected
    assert continuity._prefix_length(before, after) == prefix


def test_count_deltas_do_not_impute_missing():
    assert continuity._delta_counts(None, {'returned': 1}) is None
    assert continuity._delta_counts({'returned': 1}, None) is None
    assert continuity._delta_counts(None, None) is None
    assert continuity._delta_counts(
        {'returned': 1, 'not_received': 1}, {'returned': 2, 'not_received': 0}
    ) == {'returned': 1, 'not_received': -1}
    with pytest.raises(ValueError):
        continuity._delta_counts({'returned': 1}, {'unknown': 1})


def test_cli_digest_and_private_report(snapshots, capsys):
    common, left, right = snapshots
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    for side, snapshot in (('before', left), ('after', right)):
        for name, value in zip(('portfolio-index', 'portfolio-index-sha256',
                               'status-index', 'status-index-sha256',
                               'bundle', 'bundle-sha256'), snapshot):
            flags.extend(['--' + side + '-' + name, str(value)])
    assert continuity.main(flags) == 0
    expected = continuity.compare(common, left, right, confirmed=True)
    assert capsys.readouterr().out.strip() == expected[continuity.PIN]
    assert continuity.main([*flags, '--show-private-json']) == 0
    import json
    assert json.loads(capsys.readouterr().out) == expected
