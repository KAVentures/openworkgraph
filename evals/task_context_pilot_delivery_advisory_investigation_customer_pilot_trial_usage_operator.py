"""Export a normalized usage derivative from independently pinned trial reports.

By default, this validates the retained trial snapshot and its arithmetic.
Optional exact source-index and attempt-index pairs reproduce the original
trial custody using the existing operator, without contacting providers.
The CSV derivative is not a raw provider invoice or an independent source.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_operator as trialop
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_trial_usage as usage
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-trial-usage-package.v1'
PIN = 'advisory_customer_pilot_trial_usage_package_sha256'
CSV = 'trial-usage.csv'
PROJECTION = 'trial-usage-projection.json'
RECEIPT = 'package-receipt.json'
LIMITS = {CSV: telemetry.MAX_SOURCE_BYTES, PROJECTION: usage.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _specs(spec_path, spec_pin, trial_path, trial_pin):
    raw, spec = operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)
    trial_raw, trial_spec = operator._canonical_file(trial_path, trial_pin, matrix.MAX_SPEC_BYTES)
    pilot.validate(spec, spec_pin)
    matrix.validate(trial_spec, trial_pin)
    return raw, spec, trial_raw, trial_spec


def _template(spec_path, spec_pin, trial_path, trial_pin, target=None):
    operator._separate([Path(p) for p in (spec_path, trial_path, target) if p is not None])
    values = _specs(spec_path, spec_pin, trial_path, trial_pin)
    raw, spec, trial_raw, trial_spec = values
    result = usage.template(spec, spec_pin, trial_spec, trial_pin)
    require(_specs(spec_path, spec_pin, trial_path, trial_pin) == values, 'Original frozen specifications changed')
    return {'template': result, 'template_bytes_sha256': digest(result),
            'eligible_case_assignments': [
                {'customer_case_id': case['case_id'], 'trial_case_ids': [original['case_id']
                 for original in trial_spec['cases'] if original['scope_sha256'] == case['source_scope_sha256']]}
                for case in spec['cases']],
            'customer_arms': spec['arms'], 'trial_arms': trial_spec['arms'],
            'execution_authorized': False}


def template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial-usage mapping template required')
    return _template(*args)


def export_template(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private trial-usage template preview required')
    result = _template(*args, target=target)
    require(result['template_bytes_sha256'] == expected, 'Original trial-usage template preview changed')
    operator._save(target, canonical(result['template']), usage.MAX_BYTES)
    return expected


def _author_mapping(spec_path, spec_pin, trial_path, trial_pin, assignments, unmapped, target=None):
    operator._separate([Path(p) for p in (spec_path, trial_path, target) if p is not None])
    values = _specs(spec_path, spec_pin, trial_path, trial_pin)
    _, spec, _, trial_spec = values
    slots = {row['occurrence_id']: row for row in pilot.slots(spec, spec_pin)}
    cases = {row['case_id']: row for row in spec['cases']}
    arms = {row['arm_id']: row for row in spec['arms']}
    trial_cases = {row['case_id']: row for row in trial_spec['cases']}
    trial_arms = {row['arm_id']: row for row in trial_spec['arms']}
    require(isinstance(assignments, (list, tuple)) and isinstance(unmapped, (list, tuple))
            and len(assignments) + len(unmapped) == len(slots),
            'Explicit assignment or unmapped declaration required for every frozen occurrence')
    rows = {}
    for item in assignments:
        require(isinstance(item, (list, tuple)) and len(item) == 3,
                'Explicit occurrence, original trial case and arm required')
        ident, case_id, arm_id = item
        require(ident in slots and ident not in rows and case_id in trial_cases and arm_id in trial_arms,
                'Unknown or repeated explicit trial mapping')
        slot = slots[ident]
        rows[ident] = usage.assignment(cases[slot['case_id']], arms[slot['arm_id']],
                                       trial_cases[case_id], trial_arms[arm_id])
    for ident in unmapped:
        require(ident in slots and ident not in rows, 'Unknown or repeated explicit unmapped occurrence')
        rows[ident] = None
    require(set(rows) == set(slots), 'Original frozen occurrence population differs')
    value = usage.specification(spec, spec_pin, trial_spec, trial_pin,
                                [{'occurrence_id': ident, 'assignment': rows[ident]} for ident in slots])
    require(_specs(spec_path, spec_pin, trial_path, trial_pin) == values,
            'Original frozen specifications changed during mapping authoring')
    return {'mapping': value, 'mapping_bytes_sha256': digest(value),
            'explicitly_mapped_occurrence_count': len(assignments),
            'explicitly_unmapped_occurrence_count': len(unmapped),
            'actual_client_configuration_verified': False, 'execution_authorized': False}


def author_mapping(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial mapping authoring required')
    return _author_mapping(*args)


def export_mapping(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private trial mapping preview required')
    result = _author_mapping(*args, target=target)
    require(result['mapping_bytes_sha256'] == expected, 'Original trial mapping preview changed')
    operator._save(target, canonical(result['mapping']), usage.MAX_BYTES)
    return result


def _report(path, expected):
    raw = batch._private_bytes(path, matrix.MAX_REPORT_BYTES)
    value = client.decode(raw, matrix.MAX_REPORT_BYTES)
    require(canonical(value) == raw and value[matrix.PIN] == expected, 'Exact retained trial report required')
    return raw, value


def _values(spec_path, spec_pin, trial_path, trial_pin, report_path, report_pin, mapping_path, mapping_pin,
            source_path=None, source_pin=None, attempt_path=None, attempt_pin=None, root=None, *, additional=()):
    source_group = (source_path, source_pin, attempt_path, attempt_pin)
    require(all(p is None for p in source_group) or all(p is not None for p in source_group),
            'Complete optional original trial source index and attempt index required')
    protected = [Path(p) for p in (spec_path, trial_path, report_path, mapping_path,
                                 source_path, attempt_path, root, *additional) if p is not None]
    operator._separate(protected)
    values = _specs(spec_path, spec_pin, trial_path, trial_pin)
    _, spec, _, trial_spec = values
    report_raw, report = _report(report_path, report_pin)
    mapping_raw, mapping = operator._canonical_file(mapping_path, mapping_pin, usage.MAX_BYTES)
    reproduced = source_path is not None
    if reproduced:
        result = trialop._values(source_path, source_pin, trial_path, trial_pin, attempt_path, attempt_pin,
                                 target=report_path,
                                 additional=tuple(Path(p) for p in (spec_path, mapping_path, root, *additional) if p is not None))
        require(result[matrix.PIN] == report_pin and canonical(result) == report_raw,
                'Retained trial report differs from original attempt reproduction')
    projected = usage.project(spec, spec_pin, trial_spec, trial_pin, report, report_pin, mapping, mapping_pin)
    csv_raw = usage.normalized_csv(projected, projected[usage.PIN])
    files = {CSV: csv_raw, PROJECTION: canonical(projected)}
    receipt = {'format': FORMAT, 'frozen_customer_specification_sha256': spec_pin,
               'frozen_trial_specification_sha256': trial_pin, 'original_trial_report_sha256': report_pin,
               'original_trial_report_bytes_sha256': sha256(report_raw).hexdigest(),
               'trial_usage_mapping_bytes_sha256': mapping_pin, 'trial_usage_projection_sha256': projected[usage.PIN],
               'original_trial_source_index_bytes_sha256': source_pin,
               'original_trial_attempt_index_bytes_sha256': attempt_pin,
               'normalized_csv_bytes_sha256': sha256(csv_raw).hexdigest(),
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()],
               'original_trial_attempt_directories_reproduced': reproduced,
               'normalized_csv_is_derived_not_raw_provider_source': True,
               'provider_contacted': False, 'provider_usage_independently_verified': False,
               'actual_total_billing_verified': False, 'business_outcome_verified': False,
               'deployment_approved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()),
            'Private trial-usage package exceeds byte budget')
    require(_specs(spec_path, spec_pin, trial_path, trial_pin) == values
            and _report(report_path, report_pin)[0] == report_raw
            and operator._canonical_file(mapping_path, mapping_pin, usage.MAX_BYTES)[0] == mapping_raw,
            'Original trial-usage sources changed during reproduction')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private trial-usage package preview required')
    return _values(*args)[1]


def export(*args, root, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private trial-usage preview required')
    root = clientop._root(root)
    files, receipt = _values(*args, root=root)
    require(receipt[PIN] == expected, 'Original trial-usage preview changed')
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Exported trial-usage package differs')
    return receipt


def verify(*args, root, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained trial-usage package digest required')
    root = clientop._root(root, verify=True)
    files, receipt = _values(*args, root=root)
    require(receipt[PIN] == expected, 'Retained trial-usage package identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained trial-usage package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'author-mapping', 'export-mapping', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        for flag in ('specification', 'trial-specification'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        if operation in ('author-mapping', 'export-mapping'):
            p.add_argument('--assign', nargs=3, action='append', metavar=('OCCURRENCE', 'TRIAL_CASE', 'TRIAL_ARM'), default=[])
            p.add_argument('--unmapped', action='append', default=[])
        elif not operation.endswith('template'):
            for flag in ('trial-report', 'mapping', 'source-index', 'attempt-index'):
                required = flag in ('trial-report', 'mapping')
                p.add_argument('--' + flag, type=Path, required=required)
                p.add_argument('--' + flag + '-sha256', required=required)
        if operation in ('export-template', 'export-mapping'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output-root', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256, a.trial_specification, a.trial_specification_sha256)
        if a.operation == 'template':
            result = template(*args, confirmed=True)
            pin = result['template_bytes_sha256']
        elif a.operation == 'export-template':
            pin = export_template(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            result = {'template_bytes_sha256': pin}
        elif a.operation in ('author-mapping', 'export-mapping'):
            args = (*args, a.assign, a.unmapped)
            if a.operation == 'author-mapping':
                result = author_mapping(*args, confirmed=True)
            else:
                result = export_mapping(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result['mapping_bytes_sha256']
        else:
            args = (*args, a.trial_report, a.trial_report_sha256, a.mapping, a.mapping_sha256,
                    a.source_index, a.source_index_sha256, a.attempt_index, a.attempt_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, root=a.output_root, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Trial usage refused; inspect exact frozen trial and customer source mapping.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
