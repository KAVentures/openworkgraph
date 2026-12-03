"""Strict offline import of explicitly selected raw multi-job clarification returns.

The original portable package and any independently available packet
context are verified first. Every new raw response path is independent
and must match its supplied byte digest. Outputs are a separate private
package with original raw bytes, canonical declarations and standard
response reports for later human review. No original file is modified.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as responseop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical


def _material(root, handoff_pin, original_packets, bindings, maximum, extras=()):
    require(isinstance(bindings, (list, tuple)) and bool(bindings),
            'Explicit retained raw return bindings required')
    paths = []
    for row in bindings:
        require(isinstance(row, (tuple, list)) and len(row) == 3,
                'Complete explicit returned job ordinal, raw response path and byte digest required')
        paths.append(Path(row[1]))
    manifest, pairs, retained = handoffop._read(root, handoff_pin, original_packets, [*paths, *extras])
    require(len(bindings) <= manifest['job_count'], 'Returned binding population exceeds original handoff')
    retained_raw = []
    values = []
    for ordinal, path, pin in bindings:
        raw = storage._private_bytes(Path(path), responseop.RAW_LIMIT)
        values.append((ordinal, raw, pin))
        retained_raw.append((Path(path), raw))
    files, limits, result = returns.project(manifest, handoff_pin, pairs, values, maximum)
    require(all(storage._private_bytes(path, responseop.RAW_LIMIT) == raw for path, raw in retained_raw),
            'Original returned raw clarification changed during import')
    handoffop._repeat(retained)
    return files, limits, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private raw handoff return preview required')
    return _material(*args)[2]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact handoff return preview required')
    root = clientop._root(Path(target), verify=verify)
    files, limits, result = _material(*args, extras=[root])
    require(result[returns.PIN] == expected, 'Original raw handoff return preview changed')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limit) == files[name] for name, limit in limits.items()),
            'Retained raw handoff return package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        handoffop._recipient_flags(p)
        p.add_argument('--return', dest='bindings', nargs=3, action='append', required=True,
                       metavar=('JOB_ORDINAL', 'RAW_RESPONSE_PATH', 'RAW_RESPONSE_BYTES_SHA256'))
        p.add_argument('--max-total-bytes', type=int, required=True)
        handoffop._confirmation(p)
        if name != 'preview':
            handoffop._output(p)
    a = parser.parse_args(argv)
    try:
        bindings = [(int(ordinal), Path(path), pin) for ordinal, path, pin in a.bindings]
        args = (a.handoff, a.handoff_sha256, a.original_packet, bindings, a.max_total_bytes)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[returns.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private raw handoff return refused; inspect exact job, packet and raw response bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
