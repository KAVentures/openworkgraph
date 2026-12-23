"""Append exact retained local rounds without rewriting original declarations."""
from copy import deepcopy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_status_append as append
from evals import task_context_pilot_delivery_advisory_status_continuity as continuity
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_status_continuity import make_snapshot, snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from test_task_context_pilot_delivery_advisory_human_review import pin


@pytest.fixture
def appendable(snapshots):
    common, before, after = snapshots
    value = ws.load_json(after[2])
    packet = value['packets'][0]
    number = packet['packet_number']
    additions = [append.addition(number, row['round_id'], row['declaration_path'],
                                row['declaration_sha256'], row['intake_bundle'],
                                row['intake_bundle_sha256'])
                 for row in packet['rounds']]
    return common, before, after, additions


def test_append_and_consume(appendable, tmp_path):
    common, before, after, additions = appendable
    original = before[2].read_bytes()
    target = tmp_path / 'authored-status.json'
    result = append.preview(common, before, additions, confirmed=True)
    assert result['appended_round_count'] == 2
    assert result['changed_packet_count'] == 1
    assert result['packets'][0]['before_retained_round_count'] == 0
    assert result['packets'][0]['after_retained_round_count'] == 2
    assert result['packets'][1]['appended_round_count'] == 0
    assert not result['historical_completeness_verified']
    assert not result['provider_delivery_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    assert append.export(common, before, additions, target,
                         result[append.PIN], confirmed=True) == result
    assert append.verify(common, before, additions, target,
                         result[append.PIN], confirmed=True) == result
    assert before[2].read_bytes() == original
    assert target.read_bytes() == after[2].read_bytes()
    assert collector.sha(target.read_bytes()) == result['authored_status_index_bytes_sha256']
    # The independently authored bytes are consumed by the original status command.
    common_after = (*common, before[0], before[1], target,
                    result['authored_status_index_bytes_sha256'])
    new_snapshot = make_snapshot(common_after, tmp_path / 'authored-status-bundle')
    report = continuity.compare(common, before, new_snapshot, confirmed=True)
    assert report['round_change_counts']['appended'] == 1
    assert report['retained_round_observation_delta'] == 2
    assert report['declared_round_prefix_preserved']


def test_incremental_append_preserves_prior_prefix(appendable, tmp_path):
    common, before, after, additions = appendable
    first = append.preview(common, before, additions[:1], confirmed=True)
    target = tmp_path / 'first-index.json'
    append.export(common, before, additions[:1], target, first[append.PIN], confirmed=True)
    first_raw = target.read_bytes()
    middle = make_snapshot((*common, before[0], before[1], target,
                            first['authored_status_index_bytes_sha256']), tmp_path / 'middle')
    second = append.preview(common, middle, additions[1:], confirmed=True)
    assert second['packets'][0]['before_retained_round_count'] == 1
    assert second['packets'][0]['after_retained_round_count'] == 2
    final = tmp_path / 'final-index.json'
    append.export(common, middle, additions[1:], final, second[append.PIN], confirmed=True)
    assert final.read_bytes() == after[2].read_bytes()
    assert target.read_bytes() == first_raw


@pytest.mark.parametrize('fault', [
    'empty', 'too_many', 'unknown_packet', 'bool_packet', 'duplicate_id',
    'duplicate_bundle_pin', 'duplicate_path', 'unknown_field', 'unknown_round_field',
    'wrong_declaration_pin', 'wrong_bundle_pin', 'invented_round_id',
    'wrong_packet_custody', 'relative_path', 'cross_packet_reuse',
])
def test_bad_additions_refused(appendable, fault):
    common, before, after, additions = appendable
    additions = deepcopy(additions)
    if fault == 'empty':
        additions = []
    elif fault == 'too_many':
        additions *= append.MAX_ADDITIONS
    elif fault == 'unknown_packet':
        additions[0]['packet_number'] = 9999
    elif fault == 'bool_packet':
        additions[0]['packet_number'] = True
    elif fault == 'duplicate_id':
        additions[1]['round']['round_id'] = additions[0]['round']['round_id'].upper()
    elif fault == 'duplicate_bundle_pin':
        additions[1]['round']['intake_bundle_sha256'] = additions[0]['round']['intake_bundle_sha256']
    elif fault == 'duplicate_path':
        additions[1]['round']['declaration_path'] = additions[0]['round']['declaration_path']
    elif fault == 'unknown_field':
        additions[0]['authorized'] = True
    elif fault == 'unknown_round_field':
        additions[0]['round']['reviewed'] = True
    elif fault == 'wrong_declaration_pin':
        additions[0]['round']['declaration_sha256'] = '0' * 64
    elif fault == 'wrong_bundle_pin':
        additions[0]['round']['intake_bundle_sha256'] = '0' * 64
    elif fault == 'invented_round_id':
        additions[0]['round']['round_id'] = 'invented'
    elif fault == 'wrong_packet_custody':
        additions[0]['packet_number'] = 2
    elif fault == 'relative_path':
        additions[0]['round']['intake_bundle'] = 'relative'
    else:
        copy = deepcopy(additions[0])
        copy['packet_number'] = 2
        additions.append(copy)
    with pytest.raises(ValueError):
        append.preview(common, before, additions, confirmed=True)


@pytest.mark.parametrize('field', [1, 3, 5])
def test_bad_original_snapshot_pin(appendable, field):
    common, before, after, additions = appendable
    before = list(before)
    before[field] = '0' * 64
    with pytest.raises(ValueError):
        append.preview(common, before, additions, confirmed=True)


def test_duplicate_prior_round_refused(appendable):
    common, before, after, additions = appendable
    with pytest.raises(ValueError):
        append.preview(common, after, additions[:1], confirmed=True)


def test_original_status_tamper(appendable):
    common, before, after, additions = appendable
    path = before[4] / status.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        append.preview(common, before, additions, confirmed=True)


def test_round_artifact_tamper(appendable):
    common, before, after, additions = appendable
    path = Path(additions[0]['round']['declaration_path'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        append.preview(common, before, additions, confirmed=True)


def test_saved_index_tamper(appendable, tmp_path):
    common, before, after, additions = appendable
    target = tmp_path / 'authored.json'
    result = append.preview(common, before, additions, confirmed=True)
    append.export(common, before, additions, target, result[append.PIN], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        append.verify(common, before, additions, target, result[append.PIN], confirmed=True)


def test_wrong_preview_pin_and_protected_destinations(appendable, tmp_path):
    common, before, after, additions = appendable
    result = append.preview(common, before, additions, confirmed=True)
    target = tmp_path / 'wrong-preview.json'
    with pytest.raises(ValueError):
        append.export(common, before, additions, target, '0' * 64, confirmed=True)
    assert not target.exists()
    for target in (before[2], before[4] / 'nested.json',
                   common[1] / 'nested.json', common[3] / 'nested.json',
                   Path(additions[0]['round']['intake_bundle']) / 'nested.json',
                   Path(additions[0]['round']['declaration_path'])):
        with pytest.raises(ValueError):
            append.export(common, before, additions, target,
                          result[append.PIN], confirmed=True)


def test_confirmation_required(appendable, tmp_path):
    common, before, after, additions = appendable
    with pytest.raises(ValueError):
        append.preview(common, before, additions)
    result = append.preview(common, before, additions, confirmed=True)
    with pytest.raises(ValueError):
        append.export(common, before, additions, tmp_path / 'no.json', result[append.PIN])


def test_merge_does_not_mutate_source(appendable):
    common, before, after, additions = appendable
    old = ws.load_json(before[2])['packets']
    saved = deepcopy(old)
    added = deepcopy(additions)
    merged = append._merge(old, additions)
    assert old == saved
    assert additions == added
    assert merged == ws.load_json(after[2])['packets']


def test_cli_round_trip(appendable, tmp_path, capsys):
    common, before, after, additions = appendable
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    for name, value in zip(('portfolio-index', 'portfolio-index-sha256',
                            'status-index', 'status-index-sha256',
                            'status-bundle', 'status-bundle-sha256'), before):
        flags.extend(['--' + name, str(value)])
    for item in additions:
        row = item['round']
        flags.extend(['--append-round', str(item['packet_number']),
                      row['round_id'], row['declaration_path'], row['declaration_sha256'],
                      row['intake_bundle'], row['intake_bundle_sha256']])
    assert append.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    target = tmp_path / 'cli-authored.json'
    output = ['--output', str(target), '--append-sha256', expected]
    assert append.main(['export', *flags, *output]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == collector.sha(target.read_bytes())
    assert append.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert target.read_bytes() == after[2].read_bytes()
