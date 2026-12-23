"""Author and reproduce bounded local round evidence capsules and question intake."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_queue_operator as queueop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_queue as queue
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

require = matrix.require
canonical = matrix.canonical
digest = matrix.digest
SPEC_LIMIT = 64 * 1024


def _context(base, round_index, round_index_pin, rounds_pin, queue_pin, extras=()):
    material = queueop._material(base, round_index, round_index_pin, rounds_pin, extras,
                                 include_context=True)
    original, _, _, report, _, _, value = material
    require(value[queue.PIN] == queue_pin, 'Original retained round queue changed')
    return original, report, value


def _packet(original, report, value, base, rounds_pin, queue_pin, spec, spec_pin):
    return evidence.project(original, base[2], report, rounds_pin, value, queue_pin, spec, spec_pin)


def selection_preview(base, round_index, round_index_pin, rounds_pin, queue_pin,
                      capsule_id, mode, selected, maximum, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private evidence selection required')
    original, report, value = _context(base, round_index, round_index_pin, rounds_pin, queue_pin,
                                       [target] if target is not None else [])
    spec = evidence.specification(value, queue_pin, capsule_id, mode, selected, maximum)
    spec_pin = digest(spec)
    packet, _ = _packet(original, report, value, base, rounds_pin, queue_pin, spec, spec_pin)
    return spec, {'selection_bytes_sha256': spec_pin, 'packet_sha256': packet[evidence.PIN],
                  'frozen_inventory_count': packet['frozen_inventory_count'],
                  'selected_item_count': packet['selected_item_count'],
                  'evidence_count': packet['evidence_count'], 'packet_byte_count': len(canonical(packet)),
                  'packet_byte_budget': maximum, 'original_gate_resolved': False,
                  'external_distribution_authorized': False}


def selection_retain(*args, target, expected, verify=False, confirmed=False):
    spec, receipt = selection_preview(*args, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['selection_bytes_sha256'] == expected,
            'Original evidence selection preview changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, SPEC_LIMIT)
    require(batch._private_bytes(Path(target), SPEC_LIMIT) == raw, 'Retained evidence selection differs')
    return receipt


@replay.unchanged_sources
def _material(base, round_index, round_index_pin, rounds_pin, queue_pin,
              selection, selection_pin, extras=()):
    raw, spec = source._read_canonical(selection, selection_pin, SPEC_LIMIT)
    original, report, value = _context(base, round_index, round_index_pin, rounds_pin,
                                       queue_pin, [selection, *extras])
    packet, mapping = _packet(original, report, value, base, rounds_pin, queue_pin, spec, selection_pin)
    require(batch._private_bytes(Path(selection), SPEC_LIMIT) == raw,
            'Original retained evidence selection changed')
    return original, report, value, spec, packet, mapping


def preview(*args, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private evidence packet preview required')
    return _material(*args, extras=[target] if target is not None else [])[4]


def retain(*args, target, expected, verify=False, confirmed=False):
    packet = preview(*args, target=target, confirmed=confirmed)
    return source._saved(packet, evidence.PIN, target, expected, evidence.MAX_BYTES, verify)


def read_packet(path, pin):
    raw = batch._private_bytes(Path(path), evidence.MAX_BYTES)
    packet = inspector._json(raw, evidence.MAX_BYTES)
    evidence.validate_packet(packet, pin)
    return raw, packet


def read_response(path, pin, packet, packet_pin):
    raw = batch._private_bytes(Path(path), response.MAX_BYTES)
    report = inspector._json(raw, response.MAX_BYTES)
    response.validate_report(packet, packet_pin, report, pin)
    return raw, report


def intake_preview(base, round_index, round_index_pin, rounds_pin, queue_pin, selection, selection_pin,
                   packet_path, packet_pin, response_path, response_pin, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private advisory question intake required')
    packet_raw, packet = read_packet(packet_path, packet_pin)
    response_raw, returned = read_response(response_path, response_pin, packet, packet_pin)
    extras = [packet_path, response_path] + ([target] if target is not None else [])
    original, report, value, spec, rebuilt, _ = _material(
        base, round_index, round_index_pin, rounds_pin, queue_pin, selection, selection_pin, extras)
    require(rebuilt == packet, 'Retained evidence packet differs from exact original selection')
    result = intake.project(original, base[2], report, rounds_pin, value, queue_pin, spec,
                            selection_pin, packet_pin, returned, response_pin)
    require(batch._private_bytes(Path(packet_path), evidence.MAX_BYTES) == packet_raw
            and batch._private_bytes(Path(response_path), response.MAX_BYTES) == response_raw,
            'Original retained evidence packet or response changed during intake')
    return result


def intake_retain(*args, target, expected, verify=False, confirmed=False):
    result = intake_preview(*args, target=target, confirmed=confirmed)
    return source._saved(result, intake.PIN, target, expected, intake.MAX_BYTES, verify)


def _flags(p):
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--index-sha256', required=True)
    p.add_argument('--followup-sha256', required=True)
    p.add_argument('--round-index', type=Path, required=True)
    p.add_argument('--round-index-sha256', required=True)
    p.add_argument('--rounds-sha256', required=True)
    p.add_argument('--queue-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _base(a):
    return ((a.index, a.index_sha256, a.followup_sha256), a.round_index, a.round_index_sha256,
            a.rounds_sha256, a.queue_sha256)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    names = ('selection-preview', 'selection-export', 'selection-verify',
             'preview', 'export', 'verify', 'intake-preview', 'intake-export', 'intake-verify')
    for name in names:
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        if name.startswith('selection-'):
            p.add_argument('--capsule-id', required=True)
            p.add_argument('--mode', choices=evidence.MODES, required=True)
            p.add_argument('--item-id', action='append', required=True)
            p.add_argument('--max-packet-bytes', type=int, required=True)
        else:
            p.add_argument('--selection', type=Path, required=True)
            p.add_argument('--selection-sha256', required=True)
        if name.startswith('intake-'):
            p.add_argument('--packet', type=Path, required=True)
            p.add_argument('--packet-sha256', required=True)
            p.add_argument('--response', type=Path, required=True)
            p.add_argument('--response-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _base(a)
        if a.operation.startswith('selection-'):
            field = 'selection_bytes_sha256'
            args += (a.capsule_id, a.mode, a.item_id, a.max_packet_bytes)
            if a.operation == 'selection-preview':
                _, result = selection_preview(*args, confirmed=True)
            else:
                result = selection_retain(*args, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'selection-verify', confirmed=True)
        else:
            args += (a.selection, a.selection_sha256)
            if a.operation.startswith('intake-'):
                field = intake.PIN
                args += (a.packet, a.packet_sha256, a.response, a.response_sha256)
                if a.operation == 'intake-preview':
                    result = intake_preview(*args, confirmed=True)
                else:
                    result = intake_retain(*args, target=a.output, expected=a.expected_sha256,
                                           verify=a.operation == 'intake-verify', confirmed=True)
            else:
                field = evidence.PIN
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True)
                else:
                    result = retain(*args, target=a.output, expected=a.expected_sha256,
                                    verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private round evidence operation refused; inspect exact retained local sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
