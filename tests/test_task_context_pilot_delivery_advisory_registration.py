"""Advisory reconciliation registration derives exact original ordinals from custody."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_multi_packet import multi_packet
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def record(common, row, target):
    return registration.record(*common[:4], row['packet_id'],
                               [row[k] for k in reconciliation.PATH_FIELDS],
                               [row[k] for k in reconciliation.PIN_FIELDS],
                               target, confirmed=True)


@pytest.fixture
def descriptors(multi_packet, tmp_path):
    common, value = multi_packet
    paths, pins = [], []
    for row in value['packets']:
        target = tmp_path / (row['packet_id'] + '-descriptor.json')
        result = record(common, row, target)
        paths.append(target)
        pins.append(result[registration.PIN])
    return (*common[:4], paths, pins), value


def test_registration_round_trip(descriptors, tmp_path):
    common, original = descriptors
    for path, digest, row in zip(common[4], common[5], original['packets']):
        value = registration.read_descriptor(path, digest, common[3])
        assert value['packet_review'] == row
        assert value['selected_action_count'] == len(row['ordinals'])
        assert not value['external_distribution_authorized'] and not value['execution_authorized']
        assert 'note_bytes_sha256' not in path.read_text()
    expected = registration.preview_index(*common, confirmed=True)
    target = tmp_path / 'assembled.json'
    assert registration.export_index(*common, target, expected, confirmed=True) == expected
    assert registration.verify_index(*common, target, expected, confirmed=True) == expected
    assert ws.load_json(target) == original
    assert collector.sha(target.read_bytes()) == expected
    receipt = reconciliation.preview(*common[:4], target, expected, confirmed=True)
    assert receipt['execution_authorized'] is False


def test_explicit_descriptor_order_is_preserved(descriptors, tmp_path):
    common, original = descriptors
    reversed_args = (*common[:4], list(reversed(common[4])), list(reversed(common[5])))
    expected = registration.preview_index(*reversed_args, confirmed=True)
    target = tmp_path / 'reversed.json'
    registration.export_index(*reversed_args, target, expected, confirmed=True)
    assert ws.load_json(target)['packets'] == list(reversed(original['packets']))


@pytest.mark.parametrize('which', ['pin', 'source', 'wrong_format', 'authorization',
                                  'share', 'ordinal', 'count', 'packet_pin', 'extra_field'])
def test_bad_descriptor_refused(descriptors, which):
    common, _ = descriptors
    path = common[4][0]
    value = ws.load_json(path)
    digest, source_pin = common[5][0], common[3]
    if which == 'pin':
        digest = '0'*64
    elif which == 'source':
        source_pin = '0'*64
    elif which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'authorization':
        value['execution_authorized'] = True
    elif which == 'share':
        value['external_distribution_authorized'] = True
    elif which == 'ordinal':
        value['packet_review']['ordinals'] = [True]
    elif which == 'count':
        value['selected_action_count'] = True
    elif which == 'packet_pin':
        value['packet_sha256'] = 'bad'
    else:
        value['approved'] = True
    if which not in ('pin', 'source'):
        value = queue._digest({k: v for k, v in value.items() if k != registration.PIN},
                              registration.PIN)
        path.write_bytes(ws.json_bytes(value))
        digest = value[registration.PIN]
    with pytest.raises(ValueError):
        registration.read_descriptor(path, digest, source_pin)


@pytest.mark.parametrize('field', reconciliation.PIN_FIELDS)
def test_record_refuses_wrong_original_pin(multi_packet, tmp_path, field):
    common, value = multi_packet
    row = dict(value['packets'][0], **{field: '0'*64})
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        record(common, row, target)
    assert not target.exists()


@pytest.mark.parametrize('which', ['duplicate_path', 'duplicate_pin', 'mismatched_lengths',
                                  'no_descriptors', 'reversed_pins'])
def test_invalid_descriptor_population(descriptors, which):
    common, _ = descriptors
    paths, pins = list(common[4]), list(common[5])
    if which == 'duplicate_path':
        paths[1] = paths[0]
    elif which == 'duplicate_pin':
        pins[1] = pins[0]
    elif which == 'mismatched_lengths':
        pins.pop()
    elif which == 'no_descriptors':
        paths, pins = [], []
    else:
        pins.reverse()
    with pytest.raises(ValueError):
        registration.preview_index(*common[:4], paths, pins, confirmed=True)


def test_tampered_custody_refused_even_when_descriptor_remains(descriptors):
    common, value = descriptors
    target = Path(value['packets'][0]['packet_dir']) / advisory.FILES[1]
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        registration.preview_index(*common, confirmed=True)


def test_repinned_descriptor_cannot_transfer_original_selection(descriptors):
    common, _ = descriptors
    path = common[4][0]
    value = ws.load_json(path)
    value['packet_review']['ordinals'].reverse()
    value = queue._digest({k: v for k, v in value.items() if k != registration.PIN}, registration.PIN)
    path.write_bytes(ws.json_bytes(value))
    pins = [value[registration.PIN], common[5][1]]
    with pytest.raises(ValueError):
        registration.preview_index(*common[:5], pins, confirmed=True)


def test_wrong_preview_and_overlap(descriptors, tmp_path):
    common, value = descriptors
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        registration.export_index(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = registration.preview_index(*common, confirmed=True)
    with pytest.raises(ValueError):
        registration.export_index(*common, common[4][0], digest, confirmed=True)
    protected = Path(value['packets'][0]['human_bundle']) / 'nested.json'
    with pytest.raises(ValueError):
        registration.export_index(*common, protected, digest, confirmed=True)
    with pytest.raises(ValueError):
        registration.preview_index(*common)


def test_saved_index_tamper_refused(descriptors, tmp_path):
    common, _ = descriptors
    expected = registration.preview_index(*common, confirmed=True)
    target = tmp_path / 'index.json'
    registration.export_index(*common, target, expected, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        registration.verify_index(*common, target, expected, confirmed=True)


def test_cli_record_and_assemble(multi_packet, tmp_path, capsys):
    common, value = multi_packet
    paths, pins, source, source_pin = common[:4]
    flags = ['--source', str(source), '--source-sha256', source_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    descriptors = []
    for row in value['packets']:
        target = tmp_path / (row['packet_id'] + '.json')
        args = ['--packet-id', row['packet_id'], '--output', str(target)]
        for key in (*reconciliation.PATH_FIELDS, *reconciliation.PIN_FIELDS):
            args.extend(['--' + key.replace('_', '-'), row[key]])
        assert registration.main(['record', *flags, *args]) == 0
        digest = capsys.readouterr().out.strip()
        descriptors.extend(['--packet-review-descriptor', str(target),
                            '--packet-review-descriptor-sha256', digest])
    assert registration.main(['preview-index', *flags, *descriptors]) == 0
    digest = capsys.readouterr().out.strip()
    target = tmp_path / 'index.json'
    args = [*flags, *descriptors, '--index-sha256', digest, '--output', str(target)]
    assert registration.main(['export-index', *args]) == 0
    assert registration.main(['verify-index', *args]) == 0
    assert ws.load_json(target) == value
