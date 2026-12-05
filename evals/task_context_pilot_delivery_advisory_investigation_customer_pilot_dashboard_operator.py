"""Export an offline consolidated dashboard from exact retained customer package files."""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from . import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard
from . import task_context_pilot_delivery_advisory_customer_pilot_dashboard_html as html
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-dashboard-package.v1'
PIN = 'advisory_customer_pilot_dashboard_package_sha256'
REPORT = 'decision-dashboard.json'
HTML = 'decision-dashboard.html'
RECEIPT = 'package-receipt.json'
LIMITS = {REPORT: dashboard.MAX_BYTES, HTML: html.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _values(root, expected, target=None):
    root = clientop._root(root, verify=True)
    if target is not None:
        operator._separate([root, Path(target)])
    inspection, reports = inspector._read(root, expected, include_reports=True)
    value = dashboard.project(inspection, inspection[inspector.PIN], reports[package.REVIEW],
                              reports.get(package.LEDGER), reports.get(package.JOINT),
                              reports.get(package.EVIDENCE), reports.get(package.TELEMETRY))
    files = {REPORT: canonical(value), HTML: html.render(value, value[dashboard.PIN])}
    receipt = {'format': FORMAT, 'original_customer_package_sha256': expected,
               'original_package_inspection_sha256': inspection[inspector.PIN],
               'dashboard_sha256': value[dashboard.PIN],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'original_retained_package_bytes_checked': True,
               'original_source_bytes_reproduced_in_this_view': False,
               'source_system_outcomes_independently_verified': False,
               'actual_total_billing_verified': False, 'roi_established': False,
               'deployment_approved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private dashboard package exceeds byte budget')
    return files, receipt


def preview(root, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Explicit private retained dashboard preview required')
    return _values(root, expected)[1]


def export(root, expected, target, dashboard_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(dashboard_pin), 'Independent private dashboard preview required')
    target = clientop._root(target)
    files, receipt = _values(root, expected, target)
    require(receipt[PIN] == dashboard_pin, 'Original dashboard preview changed')
    target.mkdir(mode=0o700)
    for name, data in files.items():
        operator._save(target / name, data, LIMITS[name])
    clientop.ws.exact_names(target, tuple(files))
    require(all(batch._private_bytes(target / name, LIMITS[name]) == data for name, data in files.items()),
            'Exported dashboard package differs')
    return receipt


def verify(root, expected, target, dashboard_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(dashboard_pin), 'Independent retained dashboard digest required')
    target = clientop._root(target, verify=True)
    files, receipt = _values(root, expected, target)
    require(receipt[PIN] == dashboard_pin, 'Retained dashboard package identity differs')
    clientop.ws.exact_names(target, tuple(files))
    require(all(batch._private_bytes(target / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained dashboard differs from exact reproduction')
    clientop.ws.exact_names(target, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--package-root', type=Path, required=True)
        p.add_argument('--package-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output-root', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.package_root, a.package_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output_root, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer dashboard refused; inspect exact retained package and report identities.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
