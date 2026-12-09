"""Inspect exact retained customer package files without reopening original sources.

This command checks an independently retained receipt and all listed bytes,
fixed report identity links, and deterministic HTML reproduction from the
retained review report. It does not reconstruct the original study or
authenticate any source evidence, reviewer, provider or declared outcome.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from . import task_context_pilot_delivery_advisory_customer_pilot_package_manifest as manifest
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as accepted
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_economics_operator as jointop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_joint_evidence_operator as evidenceop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_binding_operator as telemetryop
from . import task_context_pilot_delivery_advisory_customer_pilot_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_review_html as html
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-package-inspection.v1'
PIN = 'advisory_customer_pilot_package_inspection_sha256'
MAX_BYTES = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest
REPORTS = {
    package.MEASUREMENT: (local.PIN, local.FORMAT),
    package.ACCEPTANCE: (accepted.PIN, accepted.FORMAT),
    package.REVIEW: (review.PIN, review.FORMAT),
    package.LEDGER: (costop.PIN, costop.FORMAT),
    package.JOINT: (jointop.PIN, jointop.FORMAT),
    package.EVIDENCE: (evidenceop.PIN, evidenceop.FORMAT),
    package.TELEMETRY: (telemetryop.PIN, telemetryop.FORMAT),
}


def _json(raw, limit):
    value = client.decode(raw, limit)
    require(isinstance(value, dict) and canonical(value) == raw, 'Retained package JSON is not canonical')
    return value


def _pinned(value, expected, field, kind):
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and all(value.get(key) is False for key in ('deployment_approved', 'execution_authorized',
                                                        'external_distribution_authorized')),
            'Retained package logical report digest differs')


def _source(identities, role):
    item = identities[role]
    return None if item is None else item['sha256']


def _receipt(value, expected):
    matrix.exact(value, ('format', 'manifest_bytes_sha256', 'manifest_id', 'source_identities',
                         'frozen_specification_sha256', 'observations_bytes_sha256', 'files',
                         'original_customer_declarations_reproduced', 'matched_cohort_snapshot_checked',
                         'matched_cohort_original_sources_reproduced',
                         'original_observation_assessment_evidence_index_checked',
                         'original_cost_ledger_evidence_index_checked', *package.FALSE_FIELDS, package.PIN))
    version = value['format']
    require(version in (package.FORMAT, package.FORMAT_V2), 'Unsupported retained package receipt format')
    _pinned(value, expected, package.PIN, version)
    matrix.label(value['manifest_id'])
    require(matrix.pin(value['manifest_bytes_sha256']) and value['original_customer_declarations_reproduced'] is True
            and value['matched_cohort_original_sources_reproduced'] is False
            and all(value[key] is False for key in package.FALSE_FIELDS), 'Retained receipt authority claims differ')
    identities = value['source_identities']
    fields = manifest.FIELDS if version == package.FORMAT_V2 else manifest.FIELDS_V1
    matrix.exact(identities, fields)
    require(version != package.FORMAT_V2 or (identities['telemetry_binding'] is not None
            and identities['evidence_index'] is not None), 'Retained telemetry binding requires original evidence index')
    for name in fields:
        item = identities[name]
        if item is None:
            require(name in manifest.OPTIONAL, 'Required retained source identity absent')
            continue
        matrix.exact(item, ('sha256', 'digest_kind'))
        require(matrix.pin(item['sha256']) and item['digest_kind'] ==
                ('logical' if name == 'cohort_report' else 'canonical_bytes'),
                'Retained source digest semantics differ')
    require(all(identities[name] is None for name in manifest.MATCHED) or
            all(identities[name] is not None for name in manifest.MATCHED),
            'Retained matched cohort source group is incomplete')
    require(identities['cost_ledger_evidence_index'] is None or identities['cost_ledger'] is not None,
            'Retained cost evidence index has no ledger')
    require(value['frozen_specification_sha256'] == _source(identities, 'specification')
            and value['observations_bytes_sha256'] == _source(identities, 'observations')
            and value['matched_cohort_snapshot_checked'] is (identities['cohort_report'] is not None)
            and value['original_observation_assessment_evidence_index_checked'] is (identities['evidence_index'] is not None)
            and value['original_cost_ledger_evidence_index_checked'] is (identities['cost_ledger_evidence_index'] is not None),
            'Retained source presence flags differ')
    names = package._roles({'sources': identities})
    rows = value['files']
    require(isinstance(rows, list) and len(rows) == len(names), 'Retained package file roster differs')
    for row, name in zip(rows, names):
        matrix.exact(row, ('name', 'byte_count', 'bytes_sha256', 'logical_sha256'))
        require(row['name'] == name and matrix.pin(row['bytes_sha256']), 'Retained package filename or byte pin differs')
        matrix.integer(row['byte_count'], 1, package.LIMITS[name])
        require(matrix.pin(row['logical_sha256']) if name in REPORTS else row['logical_sha256'] is None,
                'Retained report digest kind differs')
    return rows


def _common(value, receipt):
    require(value['frozen_specification_sha256'] == receipt['frozen_specification_sha256']
            and value['observations_bytes_sha256'] == receipt['observations_bytes_sha256'],
            'Retained customer report source identity differs')


def _links(receipt, reports, raw_html):
    ids = receipt['source_identities']
    measured = reports[package.MEASUREMENT]
    accepted_report = reports[package.ACCEPTANCE]
    view = reports[package.REVIEW]
    _common(measured, receipt)
    _common(accepted_report, receipt)
    require(measured['assessment_declaration_bytes_sha256'] == _source(ids, 'assessment')
            and measured['evidence_index_bytes_sha256'] == _source(ids, 'evidence_index')
            and accepted_report['criteria_bytes_sha256'] == _source(ids, 'criteria')
            and accepted_report['measurement_report_sha256'] == measured[local.PIN]
            and view['frozen_specification_sha256'] == receipt['frozen_specification_sha256']
            and view['measurement_report_sha256'] == measured[local.PIN]
            and view['acceptance_report_sha256'] == accepted_report[accepted.PIN],
            'Retained measurement, acceptance and review links differ')
    require((measured['assessment'] is None) == (ids['assessment'] is None)
            and (measured['evidence_custody'] is None) == (ids['evidence_index'] is None),
            'Retained measurement optional report presence differs')
    inner = accepted_report['acceptance']
    _pinned(inner, inner[accepted.acceptance.PIN], accepted.acceptance.PIN, accepted.acceptance.FORMAT)
    _common(inner, receipt)
    require(inner['criteria_specification_bytes_sha256'] == _source(ids, 'criteria')
            and (inner['matched_outcome_bridge_sha256'] is None) == (ids['cohort_report'] is None)
            and inner['assessment_report_sha256'] == (measured['assessment'][accepted.assess.PIN]
                if measured['assessment'] is not None else None)
            and inner['evidence_custody_sha256'] == (measured['evidence_custody'][accepted.custody.PIN]
                if measured['evidence_custody'] is not None else None),
            'Retained acceptance nested report links differ')
    require(raw_html == html.render(view, view[review.PIN]),
            'Retained HTML differs from deterministic retained review rendering')
    if package.LEDGER in reports:
        costs = reports[package.LEDGER]
        _common(costs, receipt)
        require(costs['ledger_bytes_sha256'] == _source(ids, 'cost_ledger')
                and costs['evidence_index_bytes_sha256'] == _source(ids, 'cost_ledger_evidence_index'),
                'Retained cost ledger source identities differ')
        nested = costs['ledger']
        _pinned(nested, nested[costop.ledger.PIN], costop.ledger.PIN, costop.ledger.FORMAT)
        _common(nested, receipt)
        require(nested['ledger_bytes_sha256'] == costs['ledger_bytes_sha256'],
                'Retained nested cost ledger identity differs')
    if package.JOINT in reports:
        joined = reports[package.JOINT]
        nested = joined['joint_economics']
        _pinned(nested, joined['joint_economics_sha256'], jointop.joint.PIN, jointop.joint.FORMAT)
        _common(nested, receipt)
        require(nested['assessment_declaration_bytes_sha256'] == _source(ids, 'assessment')
                and nested['cost_ledger_bytes_sha256'] == _source(ids, 'cost_ledger')
                and nested['evidence_index_bytes_sha256'] == _source(ids, 'evidence_index')
                and nested['assessment_report_sha256'] == measured['assessment'][accepted.assess.PIN]
                and nested['cost_ledger_report_sha256'] == reports[package.LEDGER]['ledger'][costop.ledger.PIN]
                and nested['evidence_custody_sha256'] == (measured['evidence_custody'][accepted.custody.PIN]
                    if measured['evidence_custody'] is not None else None),
                'Retained joint economics source links differ')
        strict = reports[package.EVIDENCE]
        coverage = strict['coverage']
        _pinned(coverage, coverage[evidenceop.gate.PIN], evidenceop.gate.PIN, evidenceop.gate.FORMAT)
        _common(coverage, receipt)
        require(strict['joint_economics_sha256'] == nested[jointop.joint.PIN]
                and coverage['joint_economics_sha256'] == nested[jointop.joint.PIN]
                and coverage['assessment_declaration_bytes_sha256'] == _source(ids, 'assessment')
                and coverage['ledger_bytes_sha256'] == _source(ids, 'cost_ledger')
                and coverage['observation_evidence_index_bytes_sha256'] == _source(ids, 'evidence_index')
                and coverage['ledger_evidence_index_bytes_sha256'] == _source(ids, 'cost_ledger_evidence_index'),
                'Retained strict evidence source links differ')
    if package.TELEMETRY in reports:
        imported = reports[package.TELEMETRY]
        _common(imported, receipt)
        require(imported['telemetry_binding_bytes_sha256'] == _source(ids, 'telemetry_binding')
                and imported['customer_evidence_index_bytes_sha256'] == _source(ids, 'evidence_index')
                and imported['original_normalized_sources_reproduced'] is True
                and imported['original_imported_evidence_paths_preserved'] is True
                and imported['source_truth_verified'] is False,
                'Retained telemetry binding report differs from original package inputs')


def _read(root, expected, *, include_reports=False):
    raw = batch._private_bytes(root / package.RECEIPT, package.LIMITS[package.RECEIPT])
    receipt = _json(raw, package.LIMITS[package.RECEIPT])
    rows = _receipt(receipt, expected)
    names = tuple(row['name'] for row in rows) + (package.RECEIPT,)
    clientop.ws.exact_names(root, names)
    payloads, reports = {}, {}
    for row in rows:
        name = row['name']
        data = batch._private_bytes(root / name, package.LIMITS[name])
        require(len(data) == row['byte_count'] and sha256(data).hexdigest() == row['bytes_sha256'],
                'Retained package artifact bytes differ')
        payloads[name] = data
        if name in REPORTS:
            field, kind = REPORTS[name]
            value = _json(data, package.LIMITS[name])
            _pinned(value, row['logical_sha256'], field, kind)
            reports[name] = value
    _links(receipt, reports, payloads[package.HTML])
    clientop.ws.exact_names(root, names)
    require(batch._private_bytes(root / package.RECEIPT, package.LIMITS[package.RECEIPT]) == raw
            and all(batch._private_bytes(root / name, package.LIMITS[name]) == data
                    for name, data in payloads.items()), 'Retained package changed during inspection')
    result = {'format': FORMAT, 'package_sha256': expected,
              'manifest_bytes_sha256': receipt['manifest_bytes_sha256'],
              'frozen_specification_sha256': receipt['frozen_specification_sha256'],
              'observations_bytes_sha256': receipt['observations_bytes_sha256'],
              'verified_file_count': len(rows), 'verified_files': rows,
              'retained_receipt_and_artifact_bytes_verified': True,
              'retained_report_identity_links_checked': True,
              'html_reproduced_from_retained_review': True,
              'original_customer_declarations_reproduced_in_this_operation': False,
              'original_source_bytes_read_in_this_operation': False,
              'original_report_arithmetic_fully_recomputed_in_this_operation': False,
              'receipt_truth_independently_verified': False,
              **dict.fromkeys(package.FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Retained package inspection exceeds byte budget')
    return (result, reports) if include_reports else result


def inspect(root, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Explicit private retained package inspection required')
    return _read(clientop._root(root, verify=True), expected)


def export(root, expected, target, inspection_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(inspection_pin), 'Independent private inspection preview required')
    operator._separate([Path(root), Path(target)])
    result = inspect(root, expected, confirmed=True)
    require(result[PIN] == inspection_pin, 'Original package inspection preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(root, expected, target, inspection_pin, *, confirmed=False):
    require(confirmed is True and matrix.pin(inspection_pin), 'Independent retained inspection digest required')
    operator._separate([Path(root), Path(target)])
    result = inspect(root, expected, confirmed=True)
    require(result[PIN] == inspection_pin and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained package inspection differs')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('inspect', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--package-root', type=Path, required=True)
        p.add_argument('--package-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'inspect':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.package_root, a.package_sha256)
        if a.operation == 'inspect':
            result = inspect(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Customer package inspection refused; inspect exact retained receipt and report bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
