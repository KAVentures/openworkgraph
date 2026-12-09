"""Verify non-destructive timeline extension and explicit prefix gates."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from evals import task_context_pilot_delivery_advisory_status_timeline_extend as extend
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_status_continuity import make_snapshot, snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from test_task_context_pilot_delivery_advisory_status_continuity import pin

REPORT = 'report_all_changes'
STRICT = 'require_round_prefix'


def retain_timeline(common, rows, tmp_path, name):
    index = tmp_path / (name + '-index.json')
    index_pin = timeline.preview_index(common, rows, confirmed=True)
    timeline.export_index(common, rows, index, index_pin, confirmed=True)
    bundle = tmp_path / (name + '-timeline')
    receipt = timeline.preview(common, index, index_pin, confirmed=True)
    timeline.export(common, index, index_pin, bundle, receipt[timeline.PIN], confirmed=True)
    return index, index_pin, bundle, receipt[timeline.PIN]


@pytest.fixture
def extendable(snapshots, tmp_path):
    common, before, after = snapshots
    value = ws.load_json(after[2])
    middle = deepcopy(value)
    middle['packets'][0]['rounds'].pop()
    middle_path = tmp_path / 'middle-status-index.json'
    middle_pin = pin(middle_path, middle)
    middle = make_snapshot((*common, after[0], after[1], middle_path, middle_pin),
                           tmp_path / 'middle-status')
    entries = [timeline.snapshot_entry('first', *before),
               timeline.snapshot_entry('middle', *middle)]
    original = retain_timeline(common, entries, tmp_path, 'original')
    additions = [timeline.snapshot_entry('last', *after)]
    return common, original, additions, entries


def test_extension_is_consumable_and_preserves_every_original_byte(extendable, tmp_path):
    common, original, additions, entries = extendable
    original_index = original[0].read_bytes()
    old_files = {name: (original[2] / name).read_bytes() for name in timeline.FILES}
    result = extend.preview(common, original, additions, STRICT, confirmed=True)
    assert result['original_snapshot_count'] == 2
    assert result['extended_snapshot_count'] == 3
    assert result['appended_snapshot_count'] == 1
    assert result['new_declared_round_prefix_preserved']
    assert result['original_snapshot_prefix_preserved']
    assert result['original_transition_prefix_preserved']
    assert result['new_adjacent_round_change_counts']['appended'] == 1
    first = result['packets'][0]
    assert first['original_last_round_count'] == 1
    assert first['extended_last_round_count'] == 2
    assert first['newly_observed_round_pins'] == 1
    assert first['removed_round_observations'] == 0
    assert first['reappearing_round_observations'] == 0
    assert not result['historical_completeness_verified']
    assert not result['execution_authorized']
    assert not result['provider_delivery_verified']
    assert result['resolved_original_action_count'] == 0
    target = tmp_path / 'extended-index.json'
    assert extend.export(common, original, additions, STRICT, target,
                         result[extend.PIN], confirmed=True) == result
    assert extend.verify(common, original, additions, STRICT, target,
                         result[extend.PIN], confirmed=True) == result
    assert ws.load_json(target)['snapshots'] == [*entries, *additions]
    assert original[0].read_bytes() == original_index
    assert all((original[2] / name).read_bytes() == raw
               for name, raw in old_files.items())
    digest = result['extended_timeline_index_bytes_sha256']
    assert digest == collector.sha(target.read_bytes())
    receipt = timeline.preview(common, target, digest, confirmed=True)
    bundle = tmp_path / 'extended'
    timeline.export(common, target, digest, bundle, receipt[timeline.PIN], confirmed=True)
    report = ws.load_json(bundle / timeline.FILES[0])
    assert report[timeline.REPORT_PIN] == result['extended_timeline_report_sha256']
    assert report['packets'][0]['retained_round_counts'] == [0, 1, 2]


def test_gate_detects_replacement_without_hiding_it(snapshots, tmp_path):
    common, before, after = snapshots
    value = ws.load_json(after[2])
    reversed_value = deepcopy(value)
    reversed_value['packets'][0]['rounds'].reverse()
    index = tmp_path / 'reversed-index.json'
    digest = pin(index, reversed_value)
    reversed_snapshot = make_snapshot((*common, after[0], after[1], index, digest),
                                      tmp_path / 'reversed-status')
    original = retain_timeline(common, [
        timeline.snapshot_entry('initial', *before),
        timeline.snapshot_entry('two-rounds', *after),
    ], tmp_path, 'original')
    additions = [timeline.snapshot_entry('reversed', *reversed_snapshot)]
    with pytest.raises(ValueError, match='truncates or replaces'):
        extend.preview(common, original, additions, STRICT, confirmed=True)
    result = extend.preview(common, original, additions, REPORT, confirmed=True)
    assert not result['new_declared_round_prefix_preserved']
    assert result['new_adjacent_round_change_counts']['replaced'] == 1
    assert result['packets'][0]['removed_round_observations'] == 0
    assert result['packets'][0]['reappearing_round_observations'] == 0
    assert not result['provider_delivery_verified']
    assert not result['execution_authorized']


def test_existing_loss_not_misrepresented_by_new_prefix_gate(snapshots, tmp_path):
    common, before, after = snapshots
    value = ws.load_json(after[2])
    reduced = deepcopy(value)
    reduced['packets'][0]['rounds'].pop()
    index = tmp_path / 'reduced-index.json'
    digest = pin(index, reduced)
    middle = make_snapshot((*common, after[0], after[1], index, digest),
                           tmp_path / 'reduced-status')
    original = retain_timeline(common, [
        timeline.snapshot_entry('two-rounds', *after),
        timeline.snapshot_entry('none', *before),
    ], tmp_path, 'original')
    additions = [timeline.snapshot_entry('one', *middle)]
    result = extend.preview(common, original, additions, STRICT, confirmed=True)
    assert result['new_declared_round_prefix_preserved']
    assert not result['entire_declared_round_prefix_preserved']
    assert result['packets'][0]['reappearing_round_observations'] == 1
    assert result['packets'][0]['newly_observed_round_pins'] == 0


@pytest.mark.parametrize('fault', [
    'empty', 'duplicate_identifier', 'duplicate_bundle', 'duplicate_bundle_pin',
    'wrong_pin', 'relative_path', 'unknown_field', 'too_many',
])
def test_bad_additions(extendable, fault):
    common, original, additions, entries = extendable
    additions = deepcopy(additions)
    if fault == 'empty':
        additions = []
    elif fault == 'duplicate_identifier':
        additions[0]['snapshot_id'] = entries[0]['snapshot_id'].upper()
    elif fault == 'duplicate_bundle':
        additions[0]['bundle'] = entries[0]['bundle']
    elif fault == 'duplicate_bundle_pin':
        additions[0]['bundle_sha256'] = entries[0]['bundle_sha256']
    elif fault == 'wrong_pin':
        additions[0]['status_index_sha256'] = '0' * 64
    elif fault == 'relative_path':
        additions[0]['bundle'] = 'relative'
    elif fault == 'unknown_field':
        additions[0]['approved'] = True
    else:
        additions *= timeline.MAX_SNAPSHOTS
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, REPORT, confirmed=True)


@pytest.mark.parametrize('field', [1, 3])
def test_original_independent_pin(extendable, field):
    common, original, additions, entries = extendable
    original = list(original)
    original[field] = '0' * 64
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, REPORT, confirmed=True)


@pytest.mark.parametrize('name', timeline.FILES)
def test_original_timeline_tamper(extendable, name):
    common, original, additions, entries = extendable
    target = original[2] / name
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, REPORT, confirmed=True)


def test_added_status_tamper(extendable):
    common, original, additions, entries = extendable
    path = Path(additions[0]['bundle']) / status.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, REPORT, confirmed=True)


def test_explicit_policy_and_confirmation(extendable):
    common, original, additions, entries = extendable
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, REPORT)
    with pytest.raises(ValueError):
        extend.preview(common, original, additions, 'automatic', confirmed=True)


def test_saved_extension_tamper(extendable, tmp_path):
    common, original, additions, entries = extendable
    result = extend.preview(common, original, additions, REPORT, confirmed=True)
    target = tmp_path / 'extended-index.json'
    extend.export(common, original, additions, REPORT, target, result[extend.PIN], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        extend.verify(common, original, additions, REPORT, target, result[extend.PIN], confirmed=True)


def test_output_pin_binds_selected_gate(extendable, tmp_path):
    common, original, additions, entries = extendable
    result = extend.preview(common, original, additions, REPORT, confirmed=True)
    strict = extend.preview(common, original, additions, STRICT, confirmed=True)
    assert result['extended_timeline_index_bytes_sha256'] == strict['extended_timeline_index_bytes_sha256']
    assert result[extend.PIN] != strict[extend.PIN]
    target = tmp_path / 'wrong-policy.json'
    with pytest.raises(ValueError):
        extend.export(common, original, additions, STRICT, target, result[extend.PIN], confirmed=True)
    assert not target.exists()


def test_refuse_protected_destinations(extendable):
    common, original, additions, entries = extendable
    result = extend.preview(common, original, additions, REPORT, confirmed=True)
    for target in (original[0], original[2] / 'nested.json',
                   common[1] / 'nested.json', common[3] / 'nested.json',
                   Path(additions[0]['bundle']) / 'nested.json',
                   Path(additions[0]['status_index'])):
        with pytest.raises(ValueError):
            extend.export(common, original, additions, REPORT, target,
                          result[extend.PIN], confirmed=True)


def test_preservation_guard_detects_changed_old_headers():
    original = {
        'snapshot_count': 2, 'workbench_sha256': 'x', 'packet_plan_sha256': 'y',
        'packet_count': 0, 'selected_packet_count': 0, 'original_action_count': 0,
        'snapshots': [{'id': 1}, {'id': 2}], 'transitions': [{'id': 1}], 'packets': [],
    }
    extended = deepcopy(original)
    extended['snapshot_count'] = 3
    extended['snapshots'].append({'id': 3})
    extended['transitions'].append({'id': 2})
    extend._check_preservation(original, extended, 2)
    extended['transitions'][0]['id'] = 9
    with pytest.raises(ValueError):
        extend._check_preservation(original, extended, 2)


def test_cli_round_trip(extendable, tmp_path, capsys):
    common, original, additions, entries = extendable
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--confirm-local', '--policy', STRICT]
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    for name, value in zip(('timeline-index', 'timeline-index-sha256',
                            'timeline-bundle', 'timeline-bundle-sha256'), original):
        flags.extend(['--' + name, str(value)])
    for row in additions:
        flags.extend(['--append-snapshot', row['snapshot_id'],
                      *(row[key] for key in timeline.ENTRY_KEYS[1:])])
    assert extend.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    target = tmp_path / 'cli-extended.json'
    output = ['--output', str(target), '--extension-sha256', expected]
    assert extend.main(['export', *flags, *output]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == collector.sha(target.read_bytes())
    assert extend.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert ws.load_json(target)['snapshots'] == [*entries, *additions]
