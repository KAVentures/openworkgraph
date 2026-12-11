"""Verify retained status timeline projections and immutable custody boundaries."""
from copy import deepcopy

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_status_continuity import make_snapshot, snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from test_task_context_pilot_delivery_advisory_status_continuity import pin


@pytest.fixture
def series(snapshots):
    common, before, after = snapshots
    rows = [timeline.snapshot_entry('initial', *before),
            timeline.snapshot_entry('later', *after)]
    return common, rows


@pytest.fixture
def indexed(series, tmp_path):
    common, rows = series
    index = tmp_path / 'timeline-index.json'
    digest = timeline.preview_index(common, rows, confirmed=True)
    assert timeline.export_index(common, rows, index, digest, confirmed=True) == digest
    assert timeline.verify_index(common, rows, index, digest, confirmed=True) == digest
    return common, rows, index, digest


def test_timeline_round_trip(indexed, tmp_path):
    common, rows, index, digest = indexed
    receipt = timeline.preview(common, index, digest, confirmed=True)
    bundle = tmp_path / 'timeline'
    assert timeline.export(common, index, digest, bundle,
                           receipt[timeline.PIN], confirmed=True) == receipt
    assert timeline.verify(common, index, digest, bundle,
                           receipt[timeline.PIN], confirmed=True) == receipt
    report = ws.load_json(bundle / timeline.FILES[0])
    assert report['snapshot_count'] == 2
    assert report['adjacent_transition_count'] == 1
    assert report['adjacent_round_change_counts']['appended'] == 1
    assert report['adjacent_round_change_counts']['unchanged'] == 1
    assert report['adjacent_prefix_preserved']
    assert report['retained_round_observation_delta'] == 2
    first = report['packets'][0]
    assert first['retained_round_counts'] == [0, 2]
    assert first['latest_declared_member_counts'][0] is None
    assert first['newly_observed_round_pin_counts'] == [2]
    assert first['removed_round_observation_counts'] == [0]
    assert first['reappearing_round_observation_counts'] == [0]
    assert not report['chronology_independently_verified']
    assert not report['historical_completeness_verified']
    assert not report['provider_delivery_verified']
    assert not report['execution_authorized']
    assert report['resolved_original_action_count'] == 0
    for name in timeline.FILES[:2]:
        raw = (bundle / name).read_bytes()
        assert str(tmp_path).encode() not in raw
        assert b'member-a' not in raw
        assert b'initial' not in raw or name.endswith('.html')
    assert receipt['files'][timeline.FILES[0]] == collector.sha(
        (bundle / timeline.FILES[0]).read_bytes())


def test_three_snapshot_history_reveals_intermediate_changes(rounds, tmp_path):
    common, value, _ = rounds
    original = deepcopy(value)
    reduced = deepcopy(value)
    reduced['packets'][0]['rounds'] = []
    # The third index differs from the first by explicit reversed round order.
    reversed_value = deepcopy(value)
    reversed_value['packets'][0]['rounds'].reverse()
    rows = []
    for name, item in (('first', original), ('reduced', reduced),
                       ('reappeared', reversed_value)):
        path = tmp_path / (name + '-timeline-index.json')
        digest = pin(path, item)
        args = (*common[:-2], path, digest)
        snap = make_snapshot(args, tmp_path / (name + '-timeline-status'))
        rows.append(timeline.snapshot_entry(name, *snap))
    index = tmp_path / 'history.json'
    common = common[:5]
    digest = timeline.preview_index(common, rows, confirmed=True)
    timeline.export_index(common, rows, index, digest, confirmed=True)
    receipt = timeline.preview(common, index, digest, confirmed=True)
    bundle = tmp_path / 'history'
    timeline.export(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)
    report = ws.load_json(bundle / timeline.FILES[0])
    packet = report['packets'][0]
    assert packet['retained_round_counts'] == [2, 0, 2]
    assert packet['removed_round_observation_counts'] == [2, 0]
    assert packet['reappearing_round_observation_counts'] == [0, 2]
    assert packet['newly_observed_round_pin_counts'] == [0, 0]
    assert packet['distinct_observed_round_pin_count'] == 2
    assert packet['adjacent_round_changes'] == ['truncated', 'appended']
    assert report['end_to_end_round_change_counts']['replaced'] == 1
    assert not report['adjacent_prefix_preserved']
    assert report['retained_round_observation_delta'] == 0


@pytest.mark.parametrize('fault', [
    'empty', 'single', 'too_many', 'duplicate_identifier',
    'duplicate_bundle_path', 'duplicate_bundle_pin', 'unknown_field',
    'changed_reused_index_pin', 'role_alias', 'relative_path', 'nested_bundle',
    'non_pin', 'bad_identifier',
])
def test_bad_entry_population(series, fault):
    common, rows = series
    rows = deepcopy(rows)
    if fault == 'empty':
        rows = []
    elif fault == 'single':
        rows.pop()
    elif fault == 'too_many':
        rows *= timeline.MAX_SNAPSHOTS
    elif fault == 'duplicate_identifier':
        rows[1]['snapshot_id'] = rows[0]['snapshot_id'].upper()
    elif fault == 'duplicate_bundle_path':
        rows[1]['bundle'] = rows[0]['bundle']
    elif fault == 'duplicate_bundle_pin':
        rows[1]['bundle_sha256'] = rows[0]['bundle_sha256']
    elif fault == 'unknown_field':
        rows[0]['approved'] = True
    elif fault == 'changed_reused_index_pin':
        rows[1]['portfolio_index_sha256'] = '0' * 64
    elif fault == 'role_alias':
        rows[1]['status_index'] = rows[0]['portfolio_index']
    elif fault == 'relative_path':
        rows[0]['bundle'] = 'relative'
    elif fault == 'nested_bundle':
        rows[1]['bundle'] = rows[0]['bundle'] + '/child'
    elif fault == 'non_pin':
        rows[0]['bundle_sha256'] = 'not-a-pin'
    else:
        rows[0]['snapshot_id'] = '../not-an-id'
    with pytest.raises(ValueError):
        timeline.preview_index(common, rows, confirmed=True)


@pytest.mark.parametrize('field', ['portfolio_index_sha256', 'status_index_sha256',
                                  'bundle_sha256'])
def test_invalid_independent_artifact_pin(series, field):
    common, rows = series
    rows = deepcopy(rows)
    rows[-1][field] = '0' * 64
    with pytest.raises(ValueError):
        timeline.preview_index(common, rows, confirmed=True)


@pytest.mark.parametrize('fault', ['wrong_scope', 'bad_format', 'extra_field',
                                  'reordered_without_new_pin', 'noncanonical'])
def test_index_tamper(indexed, fault):
    common, rows, index, digest = indexed
    value = ws.load_json(index)
    if fault == 'wrong_scope':
        value['workbench_sha256'] = '0' * 64
    elif fault == 'bad_format':
        value['format'] = 'other'
    elif fault == 'extra_field':
        value['complete'] = True
    elif fault == 'reordered_without_new_pin':
        value['snapshots'].reverse()
    if fault == 'noncanonical':
        index.write_bytes(index.read_bytes() + b' ')
        digest = collector.sha(index.read_bytes())
    else:
        new_pin = pin(index, value)
        if fault != 'reordered_without_new_pin':
            digest = new_pin
    with pytest.raises(ValueError):
        timeline.preview(common, index, digest, confirmed=True)


@pytest.mark.parametrize('name', timeline.FILES)
def test_bundle_tamper(indexed, tmp_path, name):
    common, rows, index, digest = indexed
    bundle = tmp_path / 'timeline'
    receipt = timeline.preview(common, index, digest, confirmed=True)
    timeline.export(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)
    path = bundle / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.verify(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)


def test_extra_artifact_refused(indexed, tmp_path):
    common, rows, index, digest = indexed
    bundle = tmp_path / 'timeline'
    receipt = timeline.preview(common, index, digest, confirmed=True)
    timeline.export(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)
    collector.save(bundle / 'undeclared.txt', b'private')
    with pytest.raises(ValueError):
        timeline.verify(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)


def test_target_disjoint_and_no_overwrite(indexed, tmp_path):
    common, rows, index, digest = indexed
    receipt = timeline.preview(common, index, digest, confirmed=True)
    target = tmp_path / 'wrong-pin'
    with pytest.raises(ValueError):
        timeline.export(common, index, digest, target, '0' * 64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        timeline.export(common, index, digest, common[3] / 'nested',
                        receipt[timeline.PIN], confirmed=True)
    with pytest.raises(ValueError):
        timeline.export_index(common, rows, index, digest, confirmed=True)
    bundle = tmp_path / 'valid-timeline'
    timeline.export(common, index, digest, bundle, receipt[timeline.PIN], confirmed=True)
    with pytest.raises(ValueError):
        timeline.export(common, index, digest, bundle,
                        receipt[timeline.PIN], confirmed=True)


def test_input_tamper_rejected(indexed):
    common, rows, index, digest = indexed
    from pathlib import Path
    path = Path(rows[-1]['bundle']) / status.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.preview(common, index, digest, confirmed=True)


def test_explicit_local_confirmation_required(series, indexed):
    common, rows = series
    with pytest.raises(ValueError):
        timeline.preview_index(common, rows)
    common, rows, index, digest = indexed
    with pytest.raises(ValueError):
        timeline.preview(common, index, digest)


def test_cli_round_trip(series, tmp_path, capsys):
    common, rows = series
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    snapshots_flags = []
    for row in rows:
        snapshots_flags.extend(['--snapshot', row['snapshot_id'],
                                *(row[key] for key in timeline.ENTRY_KEYS[1:])])
    assert timeline.main(['preview-index', *flags, *snapshots_flags]) == 0
    digest = capsys.readouterr().out.strip()
    index = tmp_path / 'cli-index.json'
    index_flags = ['--index', str(index), '--index-sha256', digest]
    assert timeline.main(['export-index', *flags, *snapshots_flags, *index_flags]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert timeline.main(['verify-index', *flags, *snapshots_flags, *index_flags]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert timeline.main(['preview', *flags, *index_flags]) == 0
    receipt = capsys.readouterr().out.strip()
    bundle_flags = ['--bundle', str(tmp_path / 'cli-timeline'), '--bundle-sha256', receipt]
    assert timeline.main(['export', *flags, *index_flags, *bundle_flags]) == 0
    assert capsys.readouterr().out.strip() == receipt
    assert timeline.main(['verify', *flags, *index_flags, *bundle_flags]) == 0
    assert capsys.readouterr().out.strip() == receipt
