"""Register independently verified human advisory review custody for reconciliation.

Read exact packet custody to recover original selection order. A descriptor
contains local paths and retained pins, never model or reviewer note text.
Assembling an index revalidates every packet against the original source.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_reconciliation as reconciliation
from . import task_context_pilot_delivery_continuity_advisory as advisory
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.delivery-advisory-reconciliation-descriptor.v1'
PIN = 'advisory_reconciliation_descriptor_sha256'
MAX_DESCRIPTOR = 128 * 1024
require = ab.require


def _canonical(path):
    require(isinstance(path, (str, Path)), 'Original local path required')
    return str(Path(path).resolve())


def _index(rows, source_pin):
    value = {'format': reconciliation.INDEX, 'registered_continuity_bundle_sha256': source_pin,
             'packets': rows}
    reconciliation._validate_index(value, source_pin)
    return value


def _custody(directory, pin, source_pin):
    require(ab.pin(pin) and ab.pin(source_pin), 'Independent packet custody and source pins required')
    target = ws.private_dir(directory)
    ws.exact_names(target, advisory.FILES)
    raw = batch._private_bytes(target / advisory.FILES[1], ws.MAX_JSON)
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Original custody bytes must be canonical')
    gate.exact(value, ('format', 'registered_continuity_bundle_sha256', 'packet_sha256',
                       'original_action_count', 'selected_action_count', 'mapping',
                       'execution_authorized', 'external_distribution_authorized', advisory.PIN),
               'retained private packet custody')
    require(value['format'] == advisory.CUSTODY
            and value['registered_continuity_bundle_sha256'] == source_pin
            and value[advisory.PIN] == pin
            and ab.digest({k: v for k, v in value.items() if k != advisory.PIN}) == pin
            and value['execution_authorized'] is False
            and value['external_distribution_authorized'] is False
            and ab.pin(value['packet_sha256']),
            'Original private custody digest differs')
    packet = batch._private_bytes(target / advisory.FILES[0], advisory.MAX_PACKET)
    require(collector.sha(packet) == value['packet_sha256'], 'Original packet bytes differ')
    total, selected = value['original_action_count'], value['selected_action_count']
    require(type(total) is int and 1 <= total <= reconciliation.MAX_ORIGINAL_ACTIONS
            and type(selected) is int and 1 <= selected <= min(total, advisory.MAX_SELECTED)
            and isinstance(value['mapping'], list) and len(value['mapping']) == selected,
            'Invalid retained original selection population')
    ordinals, fingerprints = [], set()
    for i, row in enumerate(value['mapping'], 1):
        gate.exact(row, ('item', 'original_ordinal', 'exact_action_payload_sha256'),
                   'retained packet mapping')
        ordinal = row['original_ordinal']
        require(type(row['item']) is int and row['item'] == i
                and type(ordinal) is int and 1 <= ordinal <= total and ordinal not in ordinals
                and ab.pin(row['exact_action_payload_sha256'])
                and row['exact_action_payload_sha256'] not in fingerprints,
                'Invalid or duplicate original packet mapping')
        ordinals.append(ordinal)
        fingerprints.add(row['exact_action_payload_sha256'])
    require(batch._private_bytes(target / advisory.FILES[1], ws.MAX_JSON) == raw
            and batch._private_bytes(target / advisory.FILES[0], advisory.MAX_PACKET) == packet,
            'Original packet custody changed while reading')
    return value, ordinals


def _row(packet_id, source_pin, artifact_paths, artifact_pins):
    require(comparison._member_id(packet_id)
            and isinstance(artifact_paths, (list, tuple))
            and isinstance(artifact_pins, (list, tuple))
            and len(artifact_paths) == len(reconciliation.PATH_FIELDS)
            and len(artifact_pins) == len(reconciliation.PIN_FIELDS)
            and all(ab.pin(pin) for pin in artifact_pins),
            'Explicit original artifact paths and independent pins required')
    row = {'packet_id': packet_id,
           **{key: _canonical(path) for key, path in zip(reconciliation.PATH_FIELDS, artifact_paths)},
           **dict(zip(reconciliation.PIN_FIELDS, artifact_pins))}
    custody, row['ordinals'] = _custody(row['packet_dir'], row['custody_sha256'], source_pin)
    _index([row], source_pin)
    return row, custody


def _descriptor(row, custody, source_pin):
    return queue._digest({
        'format': FORMAT, 'registered_continuity_bundle_sha256': source_pin,
        'packet_sha256': custody['packet_sha256'], 'selected_action_count': len(row['ordinals']),
        'packet_review': row, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }, PIN)


def _check(value, pin, source_pin):
    gate.exact(value, ('format', 'registered_continuity_bundle_sha256', 'packet_sha256',
                       'selected_action_count', 'packet_review', 'execution_authorized',
                       'external_distribution_authorized', PIN), 'packet review descriptor')
    require(ab.pin(pin) and value[PIN] == pin
            and ab.digest({k: v for k, v in value.items() if k != PIN}) == pin
            and value['format'] == FORMAT
            and value['registered_continuity_bundle_sha256'] == source_pin
            and ab.pin(value['packet_sha256'])
            and value['execution_authorized'] is False
            and value['external_distribution_authorized'] is False,
            'Original packet review descriptor differs')
    row = value['packet_review']
    _index([row], source_pin)
    require(type(value['selected_action_count']) is int
            and value['selected_action_count'] == len(row['ordinals']),
            'Original descriptor selected population differs')
    return row


def read_descriptor(path, pin, source_pin):
    raw = batch._private_bytes(path, MAX_DESCRIPTOR)
    value = collector.decode(raw)
    require(ws.json_bytes(value) == raw, 'Packet review descriptor must be canonical')
    _check(value, pin, source_pin)
    return value


def _save(target, raw, protected, limit):
    target = Path(target)
    output.disjoint_outputs([target], protected)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive private registration artifact')
    require(len(raw) <= limit, 'Registration artifact exceeds byte budget')
    collector.save(target, raw)
    require(batch._private_bytes(target, limit) == raw, 'Saved registration artifact differs')


def record(paths, pins, source, source_pin, packet_id, artifact_paths, artifact_pins, target,
           *, confirmed=False):
    require(confirmed is True, 'Explicit private packet review registration required')
    target = Path(target)
    row, custody = _row(packet_id, source_pin, artifact_paths, artifact_pins)
    original = reconciliation._original(paths, pins, source, source_pin, target)
    observations, protected = reconciliation._review_packet(original, source_pin, row, target)
    require(len(observations) == custody['selected_action_count'],
            'Original retained packet review population differs')
    value = _descriptor(row, custody, source_pin)
    _check(value, value[PIN], source_pin)
    require(_row(packet_id, source_pin, artifact_paths, artifact_pins) == (row, custody),
            'Original packet custody changed during registration')
    _save(target, ws.json_bytes(value), [source, *protected], MAX_DESCRIPTOR)
    return value


def _compose(paths, pins, source, source_pin, descriptor_paths, descriptor_pins, target=None):
    require(isinstance(descriptor_paths, (list, tuple)) and isinstance(descriptor_pins, (list, tuple))
            and 1 <= len(descriptor_paths) == len(descriptor_pins) <= reconciliation.MAX_PACKETS
            and all(ab.pin(pin) for pin in descriptor_pins),
            'Explicit ordered descriptor paths and independent pins required')
    descriptor_paths = [Path(p) for p in descriptor_paths]
    require(len({p.resolve() for p in descriptor_paths}) == len(descriptor_paths)
            and len(set(descriptor_pins)) == len(descriptor_pins),
            'Distinct retained packet review descriptors required')
    if target is not None:
        output.disjoint_outputs([target], [source, *descriptor_paths])
    descriptors = [read_descriptor(p, pin, source_pin)
                   for p, pin in zip(descriptor_paths, descriptor_pins)]
    rows = [value['packet_review'] for value in descriptors]
    index = _index(rows, source_pin)
    original = reconciliation._original(paths, pins, source, source_pin, target)
    protected = [source, *descriptor_paths]
    for descriptor, row in zip(descriptors, rows):
        custody, ordinals = _custody(row['packet_dir'], row['custody_sha256'], source_pin)
        require(ordinals == row['ordinals'] and _descriptor(row, custody, source_pin) == descriptor,
                'Original packet descriptor differs from retained custody')
        observations, inputs = reconciliation._review_packet(original, source_pin, row, target)
        require(len(observations) == descriptor['selected_action_count'],
                'Original retained review population differs')
        output.disjoint_outputs(descriptor_paths, inputs)
        protected.extend(inputs)
    require([read_descriptor(p, pin, source_pin)
             for p, pin in zip(descriptor_paths, descriptor_pins)] == descriptors,
            'Retained descriptor changed during index composition')
    require(reconciliation._original(paths, pins, source, source_pin, target) == original,
            'Original registered continuity changed during composition')
    raw = ws.json_bytes(index)
    require(len(raw) <= reconciliation.MAX_INDEX, 'Reconciliation index exceeds private byte budget')
    return raw, protected


def preview_index(*args, confirmed=False):
    require(confirmed is True, 'Explicit private index composition required')
    return collector.sha(_compose(*args)[0])


def export_index(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent index preview pin required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compose(*args[:-2], target=target)
    require(collector.sha(raw) == expected, 'Original index preview changed')
    _save(target, raw, protected, reconciliation.MAX_INDEX)
    return expected


def verify_index(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent index digest required')
    target, expected = Path(args[-2]), args[-1]
    raw, protected = _compose(*args[:-2], target=target)
    output.disjoint_outputs([target], protected)
    require(collector.sha(raw) == expected
            and batch._private_bytes(target, reconciliation.MAX_INDEX) == raw,
            'Saved index differs from exact original composition')
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('record', 'preview-index', 'export-index', 'verify-index'):
        p = commands.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True,
                       help='Original registered continuity snapshot descriptor')
        p.add_argument('--descriptor-sha256', action='append', required=True)
        p.add_argument('--source', type=Path, required=True)
        p.add_argument('--source-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'record':
            p.add_argument('--packet-id', required=True)
            for key in reconciliation.PATH_FIELDS:
                p.add_argument('--' + key.replace('_', '-'), type=Path, required=True)
            for key in reconciliation.PIN_FIELDS:
                p.add_argument('--' + key.replace('_', '-'), required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--packet-review-descriptor', type=Path, action='append', required=True)
            p.add_argument('--packet-review-descriptor-sha256', action='append', required=True)
            if name != 'preview-index':
                p.add_argument('--index-sha256', required=True)
                p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256)
    try:
        if a.command == 'record':
            paths = [getattr(a, key) for key in reconciliation.PATH_FIELDS]
            pins = [getattr(a, key) for key in reconciliation.PIN_FIELDS]
            pin = record(*common, a.packet_id, paths, pins, a.output, confirmed=True)[PIN]
        else:
            args = (*common, a.packet_review_descriptor, a.packet_review_descriptor_sha256)
            if a.command == 'preview-index':
                pin = preview_index(*args, confirmed=True)
            else:
                operation = export_index if a.command == 'export-index' else verify_index
                pin = operation(*args, a.output, a.index_sha256, confirmed=True)
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory registration refused; inspect exact original custody and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
