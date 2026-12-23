"""Standalone local manual AI handoff export and exact retained verification.

The original evidence capsule is the only required input. No coordinator
mapping, source paths, provider API credentials, or network access are used.
The human must separately authorize any disclosure to an existing AI client.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

LIMITS = {client.PACKET: evidence.MAX_BYTES, client.TEMPLATE: response.MAX_BYTES,
          client.PROMPT: client.MAX_BYTES, client.RECEIPT: client.MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(packet_path, packet_pin, maximum, target=None):
    if target is not None:
        operator._separate([Path(packet_path), Path(target)])
    raw, packet = evidenceop.read_packet(packet_path, packet_pin)
    files, receipt = client.project(packet, packet_pin, maximum)
    require(files[client.PACKET] == raw and storage._private_bytes(Path(packet_path), evidence.MAX_BYTES) == raw,
            'Original retained evidence packet changed')
    return files, receipt


def preview(packet_path, packet_pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit private manual AI handoff required')
    return _material(packet_path, packet_pin, maximum)[1]


def retain(packet_path, packet_pin, maximum, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private manual AI handoff preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(packet_path, packet_pin, maximum, root)
    require(receipt[client.PIN] == expected, 'Original manual AI handoff preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained manual AI handoff differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--max-handoff-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.packet, a.packet_sha256, a.max_handoff_bytes)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, a.output, a.expected_sha256, verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[client.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private manual AI handoff refused; inspect exact packet and explicit byte limit.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
