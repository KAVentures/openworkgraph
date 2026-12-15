"""Bounded packet plans preserve original selection and private custody."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_delivery_registered_continuity as registered
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def original(registered_pair, tmp_path):
    paths, pins = registered_pair
    source = tmp_path / 'registered'
    source_pin = registered.preview(paths, pins, confirmed=True)[registered.PIN]
    registered.export(paths, pins, source, source_pin, confirmed=True)
    return paths, pins, source, source_pin


@pytest.fixture
def plan(original, tmp_path):
    spec = planner.selection([3, 1, 2], max_items=2)
    result = planner.preview(*original, spec, confirmed=True)
    target = tmp_path / 'packet-plan.json'
    planner.export_plan(*original, spec, target, result[planner.PIN], confirmed=True)
    return (*original, target, result[planner.PIN]), result


def test_plan_round_trip(plan, tmp_path):
    common, value = plan
    assert value['packet_count'] == 2
    assert value['original']['action_count'] == value['selected']['action_count'] == 3
    assert value['omitted']['action_count'] == 0
    assert [p['original_ordinals'] for p in value['packets']] == [[3, 1], [2]]
    assert value['total_minimized_packet_bytes'] == sum(p['packet_bytes'] for p in value['packets'])
    for header in value['packets']:
        number = header['packet_number']
        target = tmp_path / ('packet-' + str(number))
        custody = planner.export_packet(*common, number, target, confirmed=True)
        assert planner.verify_packet(*common, number, target, confirmed=True) == custody
        assert custody[advisory.PIN] == header['custody_sha256']
        assert [m['original_ordinal'] for m in custody['mapping']] == header['original_ordinals']
        packet = target / advisory.FILES[0]
        assert collector.sha(packet.read_bytes()) == header['packet_sha256']
        assert len(packet.read_bytes()) == header['packet_bytes']
        for private in (b'exact_action_payload_sha256', b'original_ordinal', str(tmp_path).encode()):
            assert private not in packet.read_bytes()
    assert not value['external_distribution_authorized'] and not value['execution_authorized']


def test_omissions_are_explicit(original):
    spec = planner.selection([3])
    value = planner.preview(*original, spec, confirmed=True)
    assert value['original']['action_count'] == 3
    assert value['selected']['action_count'] == 1
    assert value['omitted']['action_count'] == 2
    for key in ('continuity_state_counts', 'retained_flag_counts'):
        for name, count in value['original'][key].items():
            assert count == value['selected'][key][name] + value['omitted'][key][name]
    assert not value['representative_selection_verified']


def test_all_actions_uses_original_order(original):
    value = planner.preview(*original, planner.selection(all_actions=True, max_items=1), confirmed=True)
    assert [p['original_ordinals'] for p in value['packets']] == [[1], [2], [3]]
    assert value['omitted']['action_count'] == 0


def test_identical_minimized_packet_bytes_are_not_independent(original):
    report = planner._source(*original)
    # Construct two distinct original rows with the same minimized categories.
    first = report['actions'][0]
    second = copy.deepcopy(first)
    second['ordinal'] = 2
    second['exact_action_payload_sha256'] = 'f'*64
    report['actions'] = [first, second]
    report['distinct_exact_action_payload_count'] = 2
    value, partitions = planner._plan(report, original[3], planner.selection([1, 2], max_items=1))
    a, b = value['packets']
    assert a['packet_sha256'] == b['packet_sha256']
    assert a['custody_sha256'] != b['custody_sha256']
    assert a['identical_minimized_bytes_in_plan'] and b['identical_minimized_bytes_in_plan']
    assert value['identical_packet_groups'] == 1
    assert not value['independent_provider_observations_verified']
    assert partitions[0][1][0] == partitions[1][1][0]


@pytest.mark.parametrize('ordinals', [None, [], [0], [True], [1, 1], [-1], [1.0], ['1']])
def test_bad_ordinals(ordinals):
    with pytest.raises((ValueError, TypeError)):
        planner.selection(ordinals)


@pytest.mark.parametrize('limits', [
    {'max_items': 0}, {'max_items': 101}, {'max_items': True},
    {'max_packet_bytes': 4095}, {'max_packet_bytes': 262145},
    {'max_packet_bytes': 1.5}, {'max_packets': 0}, {'max_packets': 13},
    {'max_packets': True}, {'all_actions': True},
])
def test_bad_limits(limits):
    with pytest.raises(ValueError):
        planner.selection([1], **limits)


def test_over_capacity_refused(original):
    for spec in (planner.selection([1, 2, 3], max_items=1, max_packets=2),
                 planner.selection([4]), planner.selection(all_actions=True, max_items=1, max_packets=2)):
        with pytest.raises(ValueError):
            planner.preview(*original, spec, confirmed=True)


def test_byte_ceiling_splits_packets(original):
    report = planner._source(*original)
    singles = [len(advisory._project(report, original[3], [i])[0][0]) for i in (1, 2, 3)]
    both = len(advisory._project(report, original[3], [1, 2, 3])[0][0])
    # Test the partitioning primitive with an exact tighter ceiling, rather
    # than depend on the fixture reaching the public 4096-byte minimum.
    spec = planner.selection([1, 2, 3])
    spec['max_packet_bytes'] = max(singles)
    assert both > spec['max_packet_bytes']
    partitions = planner._partition(report, original[3], [1, 2, 3], spec)
    assert len(partitions) > 1
    assert [i for ords, _, _ in partitions for i in ords] == [1, 2, 3]
    assert all(len(raw[0]) <= spec['max_packet_bytes'] for _, raw, _ in partitions)


def test_byte_ceiling_refuses_single_and_packet_count(original):
    report = planner._source(*original)
    spec = planner.selection([1, 2])
    spec['max_packet_bytes'] = 1
    with pytest.raises(ValueError):
        planner._partition(report, original[3], [1, 2], spec)
    spec['max_packet_bytes'] = max(len(advisory._project(report, original[3], [i])[0][0])
                                   for i in (1, 2))
    spec['max_packets'] = 1
    with pytest.raises(ValueError):
        planner._partition(report, original[3], [1, 2], spec)


@pytest.mark.parametrize('number', [0, -1, 3, True, 1.5, '1'])
def test_bad_packet_number(plan, tmp_path, number):
    common, _ = plan
    target = tmp_path / 'bad'
    with pytest.raises(ValueError):
        planner.export_packet(*common, number, target, confirmed=True)
    assert not target.exists()


@pytest.mark.parametrize('name', advisory.FILES)
def test_packet_tamper_refused(plan, tmp_path, name):
    common, _ = plan
    target = tmp_path / 'packet'
    planner.export_packet(*common, 1, target, confirmed=True)
    file = target / name
    file.write_bytes(file.read_bytes() + b' ')
    with pytest.raises(ValueError):
        planner.verify_packet(*common, 1, target, confirmed=True)


def test_repinned_modified_plan_refused(plan, tmp_path):
    common, value = plan
    value['packets'][0]['original_ordinals'] = [2, 1]
    updated = queue._digest({k: v for k, v in value.items() if k != planner.PIN}, planner.PIN)
    common[4].write_bytes(ws.json_bytes(updated))
    with pytest.raises(ValueError):
        planner.export_packet(*common[:-1], updated[planner.PIN], 1,
                              tmp_path / 'packet', confirmed=True)


def test_wrong_preview_and_overlap(original, plan, tmp_path):
    common, value = plan
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        planner.export_plan(*original, planner.selection([1]), target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        planner.export_packet(*common, 1, original[2] / 'nested', confirmed=True)
    with pytest.raises(ValueError):
        planner.export_packet(*common, 1, common[4], confirmed=True)
    with pytest.raises(ValueError):
        planner.preview(*original, planner.selection([1]))


def test_original_source_tamper_refused(plan, tmp_path):
    common, _ = plan
    target = common[2] / 'continuity.json'
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        planner.export_packet(*common, 1, tmp_path / 'packet', confirmed=True)


def test_cli_round_trip(original, tmp_path, capsys):
    paths, pins, source, source_pin = original
    flags = ['--source', str(source), '--source-sha256', source_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    options = ['--ordinal', '2', '--ordinal', '1', '--max-items', '1']
    assert planner.main(['preview', *flags, *options]) == 0
    digest = capsys.readouterr().out.strip()
    plan = tmp_path / 'plan.json'
    assert planner.main(['export-plan', *flags, *options, '--plan-sha256', digest,
                         '--output', str(plan)]) == 0
    target = tmp_path / 'packet'
    flags.extend(['--plan', str(plan), '--plan-sha256', digest, '--packet-number', '2',
                  '--output', str(target)])
    assert planner.main(['export-packet', *flags]) == 0
    result = capsys.readouterr().out.strip().splitlines()[-1]
    assert planner.main(['verify-packet', *flags]) == 0
    assert capsys.readouterr().out.strip() == result
