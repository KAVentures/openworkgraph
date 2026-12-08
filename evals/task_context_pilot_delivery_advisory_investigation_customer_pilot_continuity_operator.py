"""Reproduce an explicitly ordered private customer-pilot review history."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from . import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-continuity-index.v1'
MAX_INDEX_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(value, expected):
    matrix.exact(value, ('format', 'snapshots'))
    require(value['format'] == SPEC and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES, 'Independent exact history index required')
    rows = value['snapshots']
    require(isinstance(rows, list) and 2 <= len(rows) <= continuity.MAX_SNAPSHOTS,
            'Invalid history snapshot population')
    roots, pins = [], set()
    for row in rows:
        matrix.exact(row, ('package_root', 'package_sha256'))
        raw = row['package_root']
        require(isinstance(raw, str) and 1 <= len(raw) <= 4096 and Path(raw).is_absolute()
                and matrix.pin(row['package_sha256']) and row['package_sha256'] not in pins,
                'Distinct absolute package roots and exact independent pins required')
        pins.add(row['package_sha256'])
        roots.append(clientop._root(Path(raw), verify=True))
    operator._separate(roots)
    return roots


def specification(snapshots):
    value = {'format': SPEC, 'snapshots': [
        {'package_root': str(Path(root).absolute()), 'package_sha256': expected}
        for root, expected in snapshots]}
    _index(value, digest(value))
    return value


def _load(root, pin):
    inspection, reports = inspector._read(root, pin, include_reports=True)
    view = dashboard.project(inspection, inspection[inspector.PIN], reports[package.REVIEW],
                             reports.get(package.LEDGER), reports.get(package.JOINT),
                             reports.get(package.EVIDENCE), reports.get(package.TELEMETRY))
    report = reports[package.ACCEPTANCE]['acceptance']
    return {'package_sha256': pin, 'inspection_sha256': inspection[inspector.PIN],
            'dashboard': view, 'dashboard_sha256': view[dashboard.PIN],
            'acceptance': report, 'acceptance_sha256': report[acceptance.PIN]}


def _reproduce(index_path, index_pin, target=None):
    raw = batch._private_bytes(Path(index_path), MAX_INDEX_BYTES)
    index = inspector._json(raw, MAX_INDEX_BYTES)
    roots = _index(index, index_pin)
    paths = [Path(index_path), *roots]
    if target is not None:
        paths.append(Path(target))
    operator._separate(paths)
    inputs = [_load(root, row['package_sha256']) for root, row in zip(roots, index['snapshots'])]
    result = continuity.project(inputs)
    # Check that all retained inputs and index were unchanged across the
    # operation. This is a bounded repeat read, not an atomic FS snapshot.
    require(batch._private_bytes(Path(index_path), MAX_INDEX_BYTES) == raw,
            'History index changed during review')
    for root, row, original in zip(roots, index['snapshots'], inputs):
        require(_load(root, row['package_sha256']) == original,
                'Retained package changed during review')
    return result


def preview(index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private local history review required')
    return _reproduce(index_path, index_pin)


def export(index_path, index_pin, target, report_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(report_pin), 'Independent private preview digest required')
    result = _reproduce(index_path, index_pin, target)
    require(result[continuity.PIN] == report_pin, 'Original history preview changed')
    operator._save(Path(target), canonical(result), continuity.MAX_BYTES)
    require(batch._private_bytes(Path(target), continuity.MAX_BYTES) == canonical(result),
            'Exported history bytes differ')
    return result


def verify(index_path, index_pin, target, report_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(report_pin), 'Independent private history digest required')
    result = _reproduce(index_path, index_pin, target)
    require(result[continuity.PIN] == report_pin
            and batch._private_bytes(Path(target), continuity.MAX_BYTES) == canonical(result),
            'Retained history differs from exact reproduction')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'preview':
            result = preview(a.index, a.index_sha256, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(a.index, a.index_sha256, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[continuity.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer pilot continuity refused; inspect retained input identities privately.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
