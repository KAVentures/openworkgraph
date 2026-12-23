"""Standalone local incremental handoff for an exact packet and supplement."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

LIMITS = {client.SUPPLEMENT: supplement.MAX_BYTES, client.TEMPLATE: response.MAX_BYTES,
          client.PROMPT: client.MAX_BYTES, client.RECEIPT: client.MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical


def _read(packet_path, packet_pin, supplement_path, supplement_pin, extras=()):
    operator._separate([Path(packet_path), Path(supplement_path), *map(Path, extras)])
    packet_raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    raw = storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES)
    extra = inspector._json(raw, supplement.MAX_BYTES)
    supplement.validate_packet(packet, packet_pin, extra, supplement_pin)
    return packet_raw, packet, raw, extra


def _repeat(packet_path, supplement_path, retained):
    packet_raw, _, raw, _ = retained
    require(storage._private_bytes(Path(packet_path), evidence.MAX_BYTES) == packet_raw
            and storage._private_bytes(Path(supplement_path), supplement.MAX_BYTES) == raw,
            'Original retained packet or supplement changed during inspection')


@replay.unchanged_sources
def _material(packet_path, packet_pin, supplement_path, supplement_pin, maximum, target=None):
    retained = _read(packet_path, packet_pin, supplement_path, supplement_pin,
                     [target] if target is not None else [])
    _, packet, raw, extra = retained
    files, receipt = client.project(packet, packet_pin, extra, supplement_pin, maximum)
    require(files[client.SUPPLEMENT] == raw, 'Exact retained supplement bytes differ')
    _repeat(packet_path, supplement_path, retained)
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private incremental manual handoff required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private incremental handoff preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(*args, target=root)
    require(receipt[client.PIN] == expected, 'Original incremental handoff preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained incremental handoff differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def _flags(p):
    p.add_argument('--packet', type=Path, required=True)
    p.add_argument('--packet-sha256', required=True)
    p.add_argument('--supplement', type=Path, required=True)
    p.add_argument('--supplement-sha256', required=True)
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _args(a):
    return a.packet, a.packet_sha256, a.supplement, a.supplement_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        _flags(p)
        p.add_argument('--max-handoff-bytes', type=int, required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (*_args(a), a.max_handoff_bytes)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[client.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private incremental handoff refused; inspect exact retained packet and supplement.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
