"""Prepare and independently inspect a portable multi-supplement handoff.

Coordinator preparation reproduces the exact current portfolio and
explicitly selects still-pending supplements. Recipient inspection
uses only the portable package and independently available original
packet context. No coordinator paths or source mappings are required
on the recipient side. No provider is contacted.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator as portfolioop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical


def _prepare(args, current, expected_portfolio, selections, context_mode, disclosure, maximum, extras=()):
    require(matrix.pin(expected_portfolio), 'Independent exact current portfolio digest required')
    report, products, packets = portfolioop._material(*args, current=current, extras=extras, handoff_material=True)
    require(report[portfolio.PIN] == expected_portfolio,
            'Original retained portfolio changed before handoff')
    return handoff.from_portfolio(report, products, packets, selections, context_mode, disclosure, maximum)


def preview(args, expected_portfolio, selections, context_mode, disclosure, maximum, *, current=None, confirmed=False):
    require(confirmed is True, 'Explicit local portable handoff preview required')
    return _prepare(args, current, expected_portfolio, selections, context_mode, disclosure, maximum)[1]


def _save(root, files, manifest, expected, verify):
    limits = handoff.expected_names(manifest, expected)
    require(set(files) == set(limits), 'Exact portable handoff file population differs')
    if not verify:
        root.mkdir(mode=0o700)
        for name, raw in files.items():
            operator._save(root / name, raw, limits[name])
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limits[name]) == raw for name, raw in files.items()),
            'Retained portable handoff differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(limits))
    return manifest


def retain(args, expected_portfolio, selections, context_mode, disclosure, maximum, *,
           current=None, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact portable handoff preview required')
    root = clientop._root(Path(target), verify=verify)
    files, manifest = _prepare(args, current, expected_portfolio, selections, context_mode,
                               disclosure, maximum, [root])
    return _save(root, files, manifest, expected, verify)


def _read(root, expected, packet_bindings=(), extras=()):
    """Independently verify the portable package, without coordinator sources."""
    root = clientop._root(Path(root), verify=True)
    raw = storage._private_bytes(root / handoff.MANIFEST, handoff.MAX_MANIFEST_BYTES)
    manifest = inspector._json(raw, handoff.MAX_MANIFEST_BYTES)
    limits = handoff.expected_names(manifest, expected)
    include = manifest['context_mode'] == handoff.CONTEXT_MODES[1]
    require(isinstance(packet_bindings, (list, tuple)), 'Explicit original packet bindings required')
    require(len(packet_bindings) == (0 if include else manifest['distinct_packet_count']),
            'Supply exactly the independently available original packets, or none for an included-context package')
    paths = []
    for row in packet_bindings:
        require(isinstance(row, (tuple, list)) and len(row) == 2,
                'Exact original packet path and digest required')
        paths.append(Path(row[0]))
    operator._separate([root, *paths, *map(Path, extras)])
    clientop.ws.exact_names(root, tuple(limits))
    files = {name: storage._private_bytes(root / name, limit) for name, limit in limits.items()}
    require(files[handoff.MANIFEST] == raw, 'Retained handoff manifest changed during inspection')
    retained_packets = []
    packets = []
    for ordinal, row in enumerate(manifest['packets']):
        if include:
            packet = inspector._json(files[row['packet_name']], evidence.MAX_BYTES)
            evidence.validate_packet(packet, row['packet_sha256'])
        else:
            path, pin = packet_bindings[ordinal]
            require(pin == row['packet_sha256'], 'Independent original packet bindings must retain manifest order')
            packet_raw, packet = evidenceop.read_packet(path, pin)
            retained_packets.append((Path(path), packet_raw))
        packets.append(packet)
    pairs = []
    for row in manifest['jobs']:
        packet = packets[row['packet_ordinal'] - 1]
        extra = inspector._json(files[row['supplement_name']], supplement.MAX_BYTES)
        supplement.validate_packet(packet, row['packet_sha256'], extra, row['supplement_sha256'])
        pairs.append((packet, extra))
    handoff.validate(manifest, expected, files, pairs)
    retained = (root, limits, files, retained_packets)
    _repeat(retained)
    return manifest, pairs, retained


def _repeat(retained):
    root, limits, files, packets = retained
    clientop.ws.exact_names(root, tuple(limits))
    require(all(storage._private_bytes(root / name, limits[name]) == raw for name, raw in files.items())
            and all(storage._private_bytes(path, evidence.MAX_BYTES) == raw for path, raw in packets),
            'Original portable handoff or independent packet context changed')
    clientop.ws.exact_names(root, tuple(limits))


def inspect(root, expected, packet_bindings=(), *, confirmed=False):
    require(confirmed is True, 'Explicit local portable handoff inspection required')
    manifest, _, _ = _read(root, expected, packet_bindings)
    return manifest


def _portfolio_flags(p):
    p.add_argument('--baseline-coverage-index', type=Path, required=True)
    p.add_argument('--baseline-coverage-index-sha256', required=True)
    p.add_argument('--baseline-coverage-sha256', required=True)
    p.add_argument('--current-coverage-index', type=Path)
    p.add_argument('--current-coverage-index-sha256')
    p.add_argument('--current-coverage-sha256')
    p.add_argument('--plan', nargs=3, action='append', required=True,
                   metavar=('SPECIFICATION', 'SPECIFICATION_SHA256', 'CONTINUATION_SHA256'))
    p.add_argument('--portfolio-sha256', required=True)


def _portfolio_args(a):
    args = (a.baseline_coverage_index, a.baseline_coverage_index_sha256, a.baseline_coverage_sha256, a.plan)
    current = (a.current_coverage_index, a.current_coverage_index_sha256, a.current_coverage_sha256)
    require(all(value is None for value in current) or all(value is not None for value in current),
            'Supply all current portfolio coverage bindings or none')
    return args, current if current[0] is not None else None


def _recipient_flags(p):
    p.add_argument('--handoff', type=Path, required=True)
    p.add_argument('--handoff-sha256', required=True)
    p.add_argument('--original-packet', nargs=2, action='append', default=[],
                   metavar=('PACKET_PATH', 'PACKET_SHA256'))


def _confirmation(p):
    p.add_argument('--confirm-local', action='store_true', required=True)
    p.add_argument('--show-private-json', action='store_true')


def _output(p):
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--expected-sha256', required=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        _portfolio_flags(p)
        p.add_argument('--job', nargs=3, action='append', required=True,
                       metavar=('PLAN_ORDINAL', 'SUPPLEMENT_ORDINAL', 'SUPPLEMENT_SHA256'))
        p.add_argument('--context-mode', choices=handoff.CONTEXT_MODES, required=True)
        p.add_argument('--disclosure-mode', choices=handoff.DISCLOSURE_MODES, required=True)
        p.add_argument('--max-total-bytes', type=int, required=True)
        _confirmation(p)
        if name != 'preview':
            _output(p)
    p = sub.add_parser('inspect', allow_abbrev=False)
    _recipient_flags(p)
    _confirmation(p)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'inspect':
            result = inspect(a.handoff, a.handoff_sha256, a.original_packet, confirmed=True)
        else:
            args, current = _portfolio_args(a)
            selected = [(int(plan), int(extra), pin) for plan, extra, pin in a.job]
            params = (args, a.portfolio_sha256, selected, a.context_mode, a.disclosure_mode, a.max_total_bytes)
            if a.operation == 'preview':
                result = preview(*params, current=current, confirmed=True)
            else:
                result = retain(*params, current=current, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[handoff.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Portable clarification handoff refused; inspect exact portfolio, selection and packet bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
