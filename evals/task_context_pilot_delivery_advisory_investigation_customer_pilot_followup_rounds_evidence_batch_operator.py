"""Source-reproduced private batch planning, export, packet selection and intake.

Retain the complete coordinator batch locally. A recipient needs only one
explicitly selected packet and its independent logical digest. The batch
index, mappings, original queue and other packets must not be shared by
default. All artifact creation is exclusive; no network call is performed.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_batch as batch
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-batch-package.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_batch_package_sha256'
PLAN = 'private-batch-plan.json'
RECEIPT = 'private-batch-receipt.json'
RECEIPT_LIMIT = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def packet_name(ordinal):
    return 'packet-' + str(matrix.integer(ordinal, 1, batch.MAX_PACKETS)).zfill(2) + '.json'


@replay.unchanged_sources
def _material(base, round_index, round_index_pin, rounds_pin, queue_pin, spec_path, spec_pin, extras=()):
    raw, spec = source._read_canonical(spec_path, spec_pin, batch.MAX_SPEC_BYTES)
    original, report, value = evidenceop._context(base, round_index, round_index_pin, rounds_pin,
                                                  queue_pin, [spec_path, *extras])
    plan, packets = batch.project(original, base[2], report, rounds_pin, value, queue_pin, spec, spec_pin)
    require(storage._private_bytes(Path(spec_path), batch.MAX_SPEC_BYTES) == raw,
            'Original retained batch specification changed')
    return original, report, value, spec, plan, packets


def spec_preview(base, round_index, round_index_pin, rounds_pin, queue_pin, batch_id, mode,
                 selected, maximum_items, maximum_packet_bytes, maximum_packets,
                 maximum_total_bytes, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private evidence batch selection required')
    original, report, value = evidenceop._context(base, round_index, round_index_pin, rounds_pin,
                                                  queue_pin, [target] if target is not None else [])
    spec = batch.specification(value, queue_pin, batch_id, mode, selected,
                               max_items_per_packet=maximum_items, max_packet_bytes=maximum_packet_bytes,
                               max_packets=maximum_packets, max_total_packet_bytes=maximum_total_bytes)
    pin = digest(spec)
    plan, packets = batch.project(original, base[2], report, rounds_pin, value, queue_pin, spec, pin)
    return spec, {'specification_bytes_sha256': pin, 'batch_sha256': plan[batch.PIN],
                  'frozen_inventory_count': plan['frozen_inventory_count'],
                  'selected_item_count': plan['selected_item_count'], 'packet_count': len(packets),
                  'total_packet_byte_count': plan['total_packet_byte_count'],
                  'original_gate_resolved': False, 'external_distribution_authorized': False}


def spec_retain(*args, target, expected, verify=False, confirmed=False):
    spec, receipt = spec_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['specification_bytes_sha256'] == expected,
            'Original batch specification preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, batch.MAX_SPEC_BYTES)
    require(storage._private_bytes(Path(target), batch.MAX_SPEC_BYTES) == raw,
            'Retained batch specification differs')
    return receipt


def _files(plan, packets):
    files = {PLAN: canonical(plan)}
    limits = {PLAN: batch.MAX_PLAN_BYTES}
    entries = []
    for row, packet in zip(plan['packets'], packets):
        name = packet_name(row['ordinal'])
        raw = canonical(packet)
        require(sha256(raw).hexdigest() == row['packet_bytes_sha256'],
                'Exact planned packet bytes differ')
        files[name] = raw
        limits[name] = evidence.MAX_BYTES
        entries.append({'ordinal': row['ordinal'], 'name': name,
                        'packet_sha256': row['packet_sha256'], 'bytes_sha256': row['packet_bytes_sha256'],
                        'byte_count': row['packet_byte_count']})
    receipt = {'format': FORMAT, 'batch_sha256': plan[batch.PIN],
               'specification_bytes_sha256': plan['specification_bytes_sha256'],
               'queue_sha256': plan['queue_sha256'], 'frozen_inventory_count': plan['frozen_inventory_count'],
               'selected_item_count': plan['selected_item_count'],
               'packet_count': plan['packet_count'], 'total_packet_byte_count': plan['total_packet_byte_count'],
               'plan_bytes_sha256': sha256(files[PLAN]).hexdigest(), 'packet_files': entries,
               'original_sources_modified': False, 'provider_invoked': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    limits[RECEIPT] = RECEIPT_LIMIT
    require(all(0 < len(raw) <= limits[name] for name, raw in files.items()),
            'Private batch package exceeds retained file limits')
    return files, limits, receipt


def _verify(root, files, limits):
    clientop.ws.exact_names(root, tuple(files))
    for name, raw in files.items():
        require(storage._private_bytes(root / name, limits[name]) == raw,
                'Retained batch package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private batch package preview required')
    material = _material(*args)
    return _files(material[-2], material[-1])[2]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private batch preview required')
    root = clientop._root(Path(target), verify=verify)
    material = _material(*args, extras=[root])
    files, limits, receipt = _files(material[-2], material[-1])
    require(receipt[PIN] == expected, 'Original batch package preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    _verify(root, files, limits)
    return receipt


def _retained(args, root, package_pin, extras=()):
    root = clientop._root(Path(root), verify=True)
    require(matrix.pin(package_pin), 'Independent exact batch package digest required')
    operator._separate([root, *map(Path, extras)])
    material = _material(*args, extras=[root, *extras])
    files, limits, receipt = _files(material[-2], material[-1])
    require(receipt[PIN] == package_pin, 'Original retained batch package preview changed')
    _verify(root, files, limits)
    return material, root, files, limits, receipt


def packet_preview(args, root, package_pin, ordinal, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit single private packet selection required')
    material, root, files, limits, receipt = _retained(
        args, root, package_pin, [target] if target is not None else [])
    index = matrix.integer(ordinal, 1, receipt['packet_count']) - 1
    packet = material[-1][index]
    return packet


def packet_retain(args, root, package_pin, ordinal, target, expected, *, verify=False, confirmed=False):
    packet = packet_preview(args, root, package_pin, ordinal, target=target, confirmed=confirmed)
    return source._saved(packet, evidence.PIN, target, expected, evidence.MAX_BYTES, verify)


def _flags(p):
    evidenceop._flags(p)


def _args(a):
    return (*evidenceop._base(a), a.batch_spec, a.batch_spec_sha256)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('spec-preview', 'spec-export', 'spec-verify', 'preview', 'export', 'verify',
             'packet-preview', 'packet-export', 'packet-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('spec-'):
            p.add_argument('--batch-id', required=True)
            p.add_argument('--mode', choices=evidence.MODES, required=True)
            p.add_argument('--item-id', action='append', required=True)
            p.add_argument('--max-items-per-packet', type=int, required=True)
            p.add_argument('--max-packet-bytes', type=int, required=True)
            p.add_argument('--max-packets', type=int, required=True)
            p.add_argument('--max-total-packet-bytes', type=int, required=True)
        else:
            p.add_argument('--batch-spec', type=Path, required=True)
            p.add_argument('--batch-spec-sha256', required=True)
        if name.startswith('packet-'):
            p.add_argument('--batch-root', type=Path, required=True)
            p.add_argument('--batch-package-sha256', required=True)
            p.add_argument('--ordinal', type=int, required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation.startswith('spec-'):
            field = 'specification_bytes_sha256'
            args = (*evidenceop._base(a), a.batch_id, a.mode, a.item_id, a.max_items_per_packet,
                    a.max_packet_bytes, a.max_packets, a.max_total_packet_bytes)
            if a.operation == 'spec-preview':
                _, result = spec_preview(*args, confirmed=True)
            else:
                result = spec_retain(*args, target=a.output, expected=a.expected_sha256,
                                     verify=a.operation == 'spec-verify', confirmed=True)
        elif a.operation.startswith('packet-'):
            field = evidence.PIN
            args = (_args(a), a.batch_root, a.batch_package_sha256, a.ordinal)
            if a.operation == 'packet-preview':
                result = packet_preview(*args, confirmed=True)
            else:
                result = packet_retain(*args, a.output, a.expected_sha256,
                                       verify=a.operation == 'packet-verify', confirmed=True)
        else:
            field = PIN
            if a.operation == 'preview':
                result = preview(*_args(a), confirmed=True)
            else:
                result = retain(*_args(a), target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private evidence batch refused; inspect exact selected sources and byte budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
