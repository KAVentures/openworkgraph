"""Operator workbench preserves exact batch custody and per-packet roster."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_exchange as exchange
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_workbench as workbench
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def kit(exported, tmp_path):
    common, value, source, receipt = exported
    spec = workbench.selection(['member-a', 'member-b'], all_packets=True)
    args = (*common, source, receipt[prepared.PIN], spec)
    target = tmp_path / 'workbench'
    result = workbench.preview(*args, confirmed=True)
    workbench.export(*args, target, result[workbench.PIN], confirmed=True)
    return args, target, result


def test_workbench_round_trip(kit, tmp_path):
    args, target, result = kit
    assert workbench.verify(*args, target, result[workbench.PIN], confirmed=True) == result
    assert result['original_packet_count'] == result['selected_packet_count'] == 2
    assert result['selected_action_count'] == 3
    assert result['omitted_prepared_action_count'] == 0
    assert result['total_prompt_bytes'] == sum(r['prompt_bytes'] for r in result['packets'])
    assert not result['external_distribution_authorized'] and not result['provider_delivery_verified']
    for row in result['packets']:
        number = row['packet_number']
        packet, packet_pin, roster, roster_pin = workbench.packet_args(
            args[:6], *args[6:], target, result[workbench.PIN], number, confirmed=True)
        prompt = target / row['workbench_relative_directory'] / workbench.PROMPT
        assert exchange.verify_prompt(packet, packet_pin, prompt, row['prompt_bundle_sha256'],
                                      confirmed=True)['execution_authorized'] is False
        assert collector.sha(roster.read_bytes()) == roster_pin
        value = ws.load_json(roster)
        assert [r['member_id'] for r in value['members']] == ['member-a', 'member-b']
        assert all(r['state'] == 'not_received' for r in value['members'])
        declaration = tmp_path / ('round-' + str(number) + '.json')
        intake.template(packet, packet_pin, roster, roster_pin, 'first', declaration, confirmed=True)
        assert ws.load_json(declaration)['members'] == value['members']
        raw = (prompt / exchange.PROMPT_FILES[0]).read_bytes()
        assert str(tmp_path).encode() not in raw and b'member-a' not in raw


def test_selected_subset_preserves_omitted_population(exported, tmp_path):
    common, value, source, receipt = exported
    spec = workbench.selection(['one', 'two'], [2])
    args = (*common, source, receipt[prepared.PIN], spec)
    result = workbench.preview(*args, confirmed=True)
    assert result['selected_packet_count'] == result['omitted_packet_count'] == 1
    assert result['selected_action_count'] == 1
    assert result['omitted_prepared_action_count'] == 2
    target = tmp_path / 'workbench'
    workbench.export(*args, target, result[workbench.PIN], confirmed=True)
    with pytest.raises(ValueError):
        workbench.packet_args(common, source, receipt[prepared.PIN], spec, target,
                              result[workbench.PIN], 1, confirmed=True)


def test_packet_selection_order_is_explicit(exported):
    common, _, source, receipt = exported
    spec = workbench.selection(['one', 'two'], [2, 1])
    result = workbench.preview(*common, source, receipt[prepared.PIN], spec, confirmed=True)
    assert [r['packet_number'] for r in result['packets']] == [2, 1]


@pytest.mark.parametrize('members', [[], ['one'], ['one', 'ONE'], ['../a', 'b'],
                                    [True, 'two'], ['a'] * 9])
def test_bad_roster(members):
    with pytest.raises((ValueError, TypeError)):
        workbench.selection(members, all_packets=True)


@pytest.mark.parametrize('numbers', [[], [0], [True], [1, 1], [13], [1.5], ['1']])
def test_bad_numbers(numbers):
    with pytest.raises(ValueError):
        workbench.selection(['one', 'two'], numbers)


def test_number_outside_batch_refused(exported):
    common, _, source, receipt = exported
    spec = workbench.selection(['one', 'two'], [3])
    with pytest.raises(ValueError):
        workbench.preview(*common, source, receipt[prepared.PIN], spec, confirmed=True)


@pytest.mark.parametrize('which', ['selection', 'receipt', 'roster', 'prompt', 'template',
                                  'prompt_receipt', 'extra_directory', 'extra_file', 'symlink'])
def test_tampering_refused(kit, tmp_path, which):
    args, target, result = kit
    packet = target / result['packets'][0]['workbench_relative_directory']
    if which == 'selection':
        path = target / workbench.SPEC_FILE
    elif which == 'receipt':
        path = target / workbench.RECEIPT
    elif which == 'roster':
        path = packet / workbench.ROSTER
    elif which in ('prompt', 'template', 'prompt_receipt'):
        path = packet / workbench.PROMPT / exchange.PROMPT_FILES[
            ('prompt', 'template', 'prompt_receipt').index(which)]
    elif which == 'extra_directory':
        (packet / 'extra').mkdir()
        path = None
    elif which == 'extra_file':
        collector.save(packet / 'extra.txt', b'extra')
        path = None
    else:
        path = packet / workbench.ROSTER
        copy = tmp_path / 'copied.json'
        collector.save(copy, path.read_bytes())
        path.unlink()
        path.symlink_to(copy)
        path = None
    if path:
        path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises((ValueError, OSError)):
        workbench.verify(*args, target, result[workbench.PIN], confirmed=True)


def test_source_tamper_refused(kit):
    args, target, result = kit
    source = args[6] / prepared.RECEIPT
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        workbench.verify(*args, target, result[workbench.PIN], confirmed=True)


def test_wrong_preview_and_overlap(exported, tmp_path):
    common, _, source, receipt = exported
    spec = workbench.selection(['one', 'two'], all_packets=True)
    args = (*common, source, receipt[prepared.PIN], spec)
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        workbench.export(*args, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = workbench.preview(*args, confirmed=True)[workbench.PIN]
    with pytest.raises(ValueError):
        workbench.export(*args, source / 'nested', digest, confirmed=True)
    with pytest.raises(ValueError):
        workbench.preview(*args)


def test_cli_round_trip(exported, tmp_path, capsys):
    common, _, source, receipt = exported
    paths, pins, original, original_pin, plan, plan_pin = common
    flags = ['--source', str(original), '--source-sha256', original_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(source), '--batch-sha256', receipt[prepared.PIN],
             '--member', 'one', '--member', 'two', '--all-packets', '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert workbench.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'workbench'), '--bundle-sha256', digest])
    assert workbench.main(['export', *flags]) == 0
    assert workbench.main(['verify', *flags]) == 0
