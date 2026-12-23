"""Export one private offline browser workbench from an exact retained capsule."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_client_workbench as workbench
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

LIMITS = {workbench.HTML: workbench.MAX_HTML_BYTES, workbench.RECEIPT: workbench.MAX_RECEIPT_BYTES}
require = matrix.require
canonical = matrix.canonical


@replay.unchanged_sources
def _material(path, pin, maximum, target=None):
    if target is not None:
        operator._separate([Path(path), Path(target)])
    raw, packet = evidenceop.read_packet(path, pin)
    files, result = workbench.project(packet, pin, maximum)
    require(storage._private_bytes(Path(path), evidence.MAX_BYTES) == raw,
            'Original retained evidence packet changed')
    return files, result


def preview(path, pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit private offline evidence workbench required')
    return _material(path, pin, maximum)[1]


def retain(path, pin, maximum, target, expected, *, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private offline workbench preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _material(path, pin, maximum, root)
    require(result[workbench.PIN] == expected, 'Original offline workbench preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(storage._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained offline workbench differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return result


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
        print(canonical(result).decode('ascii') if a.show_private_json else result[workbench.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private offline workbench refused; inspect exact packet and local output.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
