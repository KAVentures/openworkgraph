"""Private source binding for an exact retained trial-usage derivative.

The binding names the original frozen trial specification, retained logical
report, exact mapping, optional original attempt sources and the retained
derivative package. It does not contain credentials or executable commands.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_operator as usageop
from . import task_context_pilot_delivery_advisory_customer_pilot_trial_usage as usage
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

BINDING = 'openworkgraph.delivery-advisory-customer-pilot-trial-usage-binding.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-trial-usage-binding-report.v1'
PIN = 'advisory_customer_pilot_trial_usage_binding_sha256'
MAX_BYTES = 128 * 1024
REQUIRED = ('trial_specification', 'trial_report', 'mapping', 'usage_package')
OPTIONAL = ('source_index', 'attempt_index')
ROLES = (*REQUIRED, *OPTIONAL)
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pair(path, pin, optional=False):
    if path is None:
        require(optional and pin is None, 'Complete exact trial usage source binding required')
        return None
    return scope.pair(path, pin)


def validate(value, expected, spec_pin):
    matrix.exact(value, ('format', 'frozen_customer_specification_sha256', 'sources',
                         'normalized_csv_bytes_sha256'))
    require(value['format'] == BINDING and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES and matrix.pin(spec_pin)
            and value['frozen_customer_specification_sha256'] == spec_pin
            and matrix.pin(value['normalized_csv_bytes_sha256']),
            'Exact private trial usage derivative binding required')
    sources = value['sources']
    matrix.exact(sources, ROLES)
    paths = []
    for role in ROLES:
        row = sources[role]
        if row is None:
            require(role in OPTIONAL, 'Required original derivative source missing')
            continue
        scope._pair(row)
        path = Path(row['path'])
        require(path.resolve() == path and not path.is_symlink(),
                'Canonical nonsymlink derivative source required')
        paths.append(path)
    require((sources['source_index'] is None) == (sources['attempt_index'] is None),
            'Complete optional original attempt source group required')
    operator._separate(paths)
    return value


def _args(value):
    sources = value['sources']
    roles = ('trial_specification', 'trial_report', 'mapping', 'source_index', 'attempt_index')
    return tuple(part for role in roles for part in (
        (Path(sources[role]['path']), sources[role]['sha256']) if sources[role] is not None else (None, None)))


def _reproduce(spec_path, spec_pin, value, additional=()):
    root = clientop._root(Path(value['sources']['usage_package']['path']), verify=True)
    expected = value['sources']['usage_package']['sha256']
    files, receipt = usageop._values(spec_path, spec_pin, *_args(value), root=root, additional=additional)
    require(receipt[usageop.PIN] == expected
            and receipt['normalized_csv_bytes_sha256'] == value['normalized_csv_bytes_sha256'],
            'Retained trial usage package identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, usageop.LIMITS[name]) == data
                for name, data in files.items()), 'Retained trial usage package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    projected = client.decode(files[usageop.PROJECTION], usage.MAX_BYTES)
    require(canonical(projected) == files[usageop.PROJECTION]
            and projected[usage.PIN] == receipt['trial_usage_projection_sha256'],
            'Original retained trial usage projection differs')
    return files, receipt, projected


def _author(spec_path, spec_pin, trial_path, trial_pin, report_path, report_pin, mapping_path, mapping_pin,
            root, receipt_pin, source_path=None, source_pin=None, attempt_path=None, attempt_pin=None, target=None):
    root = clientop._root(root, verify=True)
    raw = batch._private_bytes(root / usageop.RECEIPT, usageop.LIMITS[usageop.RECEIPT])
    retained = client.decode(raw, usageop.LIMITS[usageop.RECEIPT])
    require(canonical(retained) == raw and retained[usageop.PIN] == receipt_pin,
            'Exact independently retained derivative receipt required')
    value = {'format': BINDING, 'frozen_customer_specification_sha256': spec_pin,
             'sources': {'trial_specification': _pair(trial_path, trial_pin),
                         'trial_report': _pair(report_path, report_pin),
                         'mapping': _pair(mapping_path, mapping_pin),
                         'usage_package': _pair(root, receipt_pin),
                         'source_index': _pair(source_path, source_pin, True),
                         'attempt_index': _pair(attempt_path, attempt_pin, True)},
             'normalized_csv_bytes_sha256': retained['normalized_csv_bytes_sha256']}
    validate(value, digest(value), spec_pin)
    _reproduce(spec_path, spec_pin, value, (Path(target),) if target is not None else ())
    return {'binding': value, 'binding_bytes_sha256': digest(value),
            'retained_trial_usage_package_reproduced': True, 'execution_authorized': False}


def author(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial usage derivative binding required')
    return _author(*args)


def export_binding(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private derivative binding preview required')
    result = _author(*args, target=target)
    require(result['binding_bytes_sha256'] == expected, 'Original derivative binding preview changed')
    operator._save(target, canonical(result['binding']), MAX_BYTES)
    return result


def _values(spec_path, spec_pin, binding_path, binding_pin, csv_path, csv_pin, additional=()):
    raw, value = operator._canonical_file(binding_path, binding_pin, MAX_BYTES)
    validate(value, binding_pin, spec_pin)
    root = Path(value['sources']['usage_package']['path'])
    require(Path(csv_path) == root / usageop.CSV and csv_pin == value['normalized_csv_bytes_sha256'],
            'Normalized derivative must use the exact retained package CSV path and digest')
    files, receipt, projection = _reproduce(
        spec_path, spec_pin, value, (Path(binding_path), *(Path(p) for p in additional)))
    require(operator._canonical_file(binding_path, binding_pin, MAX_BYTES)[0] == raw,
            'Original derivative binding changed during verification')
    emitted = []
    for row in projection['occurrences']:
        if row['state'] != usage.STATES[-1]:
            continue
        for trial in row['trials']:
            require(matrix.pin(trial['client_result_sha256']), 'Complete derivative lacks original result digest')
            emitted.append({'occurrence_id': row['occurrence_id'], 'trial_id': trial['trial_id'],
                            'client_result_sha256': trial['client_result_sha256']})
    require(len({row['client_result_sha256'] for row in emitted}) == len(emitted),
            'Repeated exact original result in complete derivative')
    result = {'format': FORMAT, 'frozen_customer_specification_sha256': spec_pin,
              'binding_bytes_sha256': binding_pin, 'trial_usage_package_sha256': receipt[usageop.PIN],
              'trial_usage_projection_sha256': projection[usage.PIN],
              'original_trial_report_sha256': receipt['original_trial_report_sha256'],
              'normalized_csv_bytes_sha256': csv_pin,
              'emitted_original_trial_count': len(emitted), 'emitted_original_trials': emitted,
              'retained_trial_usage_package_reproduced': True,
              'original_trial_attempt_directories_reproduced': receipt['original_trial_attempt_directories_reproduced'],
              'normalized_csv_is_derived_not_raw_provider_source': True,
              'provider_usage_independently_verified': False, 'actual_total_billing_verified': False,
              'provider_contacted': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private derivative binding report exceeds budget')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private derivative verification required')
    return _values(*args)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author', 'export-binding', 'preview'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        roles = ('specification', 'trial-specification', 'trial-report', 'mapping', 'usage-package',
                 'source-index', 'attempt-index') if operation != 'preview' else ('specification', 'binding', 'csv')
        for role in roles:
            required = role not in ('source-index', 'attempt-index')
            p.add_argument('--' + role, type=Path, required=required)
            p.add_argument('--' + role + '-sha256', required=required)
        if operation == 'export-binding':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256)
        if a.operation == 'preview':
            result = preview(*args, a.binding, a.binding_sha256, a.csv, a.csv_sha256, confirmed=True)
            pin = result[PIN]
        else:
            args = (*args, a.trial_specification, a.trial_specification_sha256, a.trial_report,
                    a.trial_report_sha256, a.mapping, a.mapping_sha256, a.usage_package,
                    a.usage_package_sha256, a.source_index, a.source_index_sha256,
                    a.attempt_index, a.attempt_index_sha256)
            if a.operation == 'author':
                result = author(*args, confirmed=True)
            else:
                result = export_binding(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result['binding_bytes_sha256']
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Trial usage binding refused; inspect exact original derivative custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
