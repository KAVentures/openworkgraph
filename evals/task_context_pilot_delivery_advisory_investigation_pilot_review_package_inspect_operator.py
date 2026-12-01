"""Fast local verification of retained pilot package bytes.

An independently retained logical receipt digest is required. This inspection
checks fixed filenames, exact bytes and internal brief/disposition bindings.
It does not reopen original source directories, rerender HTML, authenticate
declarations, or establish that a pinned receipt was honestly constructed.
Use pilot-package verify for fresh independent source reproduction.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_pilot_review_package_operator as package
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-pilot-package-inspection.v1'
PIN = 'advisory_pilot_package_inspection_sha256'
MAX_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

FALSE_FIELDS = ('provider_contacted', 'actual_billed_cost_verified', 'semantic_correctness_independently_verified',
                'decision_authority_verified', 'provider_ranking_established', 'deployment_approved',
                'execution_authorized', 'external_distribution_authorized')


def _receipt(value, expected):
    matrix.exact(value, ('format', 'manifest_bytes_sha256', 'declared_manifest_id', 'source_identities',
                         'frozen_specification_sha256', 'trial_report_sha256', 'brief_sha256',
                         'disposition_sha256', 'files', 'original_retained_sources_reproduced', *FALSE_FIELDS,
                         package.PIN))
    client._pinned(value, expected, package.PIN, package.FORMAT)
    matrix.label(value['declared_manifest_id'])
    require(all(matrix.pin(value[key]) for key in ('manifest_bytes_sha256', 'frozen_specification_sha256',
                'trial_report_sha256', 'brief_sha256'))
            and all(value[key] is False for key in FALSE_FIELDS)
            and value['original_retained_sources_reproduced'] is True,
            'Invalid original retained package receipt contract')
    sources = value['source_identities']
    matrix.exact(sources, manifest.FIELDS)
    for name in manifest.FIELDS:
        item = sources[name]
        if item is None:
            require(name in manifest.OPTIONAL_FIELDS, 'Missing original package source identity')
            continue
        matrix.exact(item, ('sha256', 'digest_kind'))
        require(matrix.pin(item['sha256']) and item['digest_kind'] ==
                ('logical' if name in manifest.LOGICAL else 'canonical_bytes'),
                'Original package source digest semantics differ')
    require(sources['specification']['sha256'] == value['frozen_specification_sha256']
            and sources['trial_report']['sha256'] == value['trial_report_sha256'],
            'Original package receipt source identities differ')
    has_disposition = sources['disposition_declaration'] is not None
    require(matrix.pin(value['disposition_sha256']) if has_disposition else value['disposition_sha256'] is None,
            'Original optional disposition identity differs')
    expected_names = (package.BRIEF, package.HTML, *((package.DISPOSITION,) if has_disposition else ()))
    rows = value['files']
    require(isinstance(rows, list) and len(rows) == len(expected_names), 'Original package file roster differs')
    for row, name in zip(rows, expected_names):
        matrix.exact(row, ('name', 'byte_count', 'bytes_sha256'))
        require(row['name'] == name and matrix.pin(row['bytes_sha256']), 'Unexpected original package filename')
        matrix.integer(row['byte_count'], 1, package.LIMITS[name])
    return rows


def _json(raw, limit):
    value = client.decode(raw, limit)
    require(canonical(value) == raw, 'Retained package JSON is not canonical')
    return value


def _disposition(raw, value, receipt):
    report = _json(raw, brief.MAX_BYTES)
    matrix.exact(report, ('format', 'review_brief_sha256', 'declaration_bytes_sha256',
                         'private_decision_owner_label', 'frozen_arm_count', 'disposition_state_counts', 'arms',
                         'decision_owner_identity_verified', 'decision_authority_verified',
                         'semantic_correctness_independently_verified', 'provider_ranking_established',
                         'business_outcome_verified', 'deployment_approved', 'execution_authorized',
                         'external_distribution_authorized', brief.DECISION_PIN))
    client._pinned(report, receipt['disposition_sha256'], brief.DECISION_PIN, brief.DECISION)
    require(report['review_brief_sha256'] == receipt['brief_sha256']
            and report['declaration_bytes_sha256'] == receipt['source_identities']['disposition_declaration']['sha256']
            and report['frozen_arm_count'] == value['frozen_arm_count']
            and all(report[key] is False for key in ('decision_owner_identity_verified', 'decision_authority_verified',
                'semantic_correctness_independently_verified', 'provider_ranking_established',
                'business_outcome_verified', 'deployment_approved', 'execution_authorized',
                'external_distribution_authorized')), 'Original disposition source binding differs')
    matrix.label(report['private_decision_owner_label'])
    rows = report['arms']
    require(isinstance(rows, list) and len(rows) == len(value['arms']), 'Original disposition population differs')
    counts = dict.fromkeys(brief.STATES, 0)
    for row, arm in zip(rows, value['arms']):
        matrix.exact(row, ('arm_id', 'arm_review_row_sha256', 'state', 'declared_date',
                           'private_reason_sha256', 'all_declared_criteria_met',
                           'any_declared_criterion_not_met', 'any_declared_criterion_unresolved',
                           'governance_referral_with_outstanding_criteria', 'deployment_approved'))
        require(all(row[key] == arm[key] for key in ('arm_id', 'arm_review_row_sha256',
                'all_declared_criteria_met', 'any_declared_criterion_not_met', 'any_declared_criterion_unresolved'))
                and row['state'] in brief.STATES and row['deployment_approved'] is False
                and row['governance_referral_with_outstanding_criteria'] is
                    (row['state'] == brief.STATES[-1] and not arm['all_declared_criteria_met']),
                'Original disposition does not bind exact brief arm')
        if row['state'] == 'pending':
            require(row['declared_date'] is None and row['private_reason_sha256'] is None,
                    'Pending disposition contains undeclared evidence')
        else:
            require(isinstance(row['declared_date'], str) and
                    brief.date.fromisoformat(row['declared_date']).isoformat() == row['declared_date']
                    and matrix.pin(row['private_reason_sha256']), 'Original declared disposition metadata differs')
        counts[row['state']] += 1
    require(report['disposition_state_counts'] == counts, 'Original disposition state counts differ')


def _read(root, expected):
    raw_receipt = batch._private_bytes(root / package.RECEIPT, package.LIMITS[package.RECEIPT])
    receipt = _json(raw_receipt, package.LIMITS[package.RECEIPT])
    rows = _receipt(receipt, expected)
    names = tuple(row['name'] for row in rows) + (package.RECEIPT,)
    clientop.ws.exact_names(root, names)
    files = {}
    for row in rows:
        name = row['name']
        raw = batch._private_bytes(root / name, package.LIMITS[name])
        require(len(raw) == row['byte_count'] and sha256(raw).hexdigest() == row['bytes_sha256'],
                'Retained package artifact differs from exact independent receipt')
        files[name] = raw
    value = _json(files[package.BRIEF], brief.MAX_BYTES)
    brief._brief(value, receipt['brief_sha256'])
    for key in ('frozen_specification_sha256', 'trial_report_sha256'):
        require(value[key] == receipt[key], 'Original brief source binding differs')
    sources = receipt['source_identities']
    for role, key in (('agreement_report', 'original_agreement_sha256'),
                      ('criteria', 'criteria_specification_bytes_sha256'), ('tariff_roster', 'tariff_roster_bytes_sha256')):
        require(sources[role]['sha256'] == value[key], 'Original brief source identity differs')
    require((sources['resolution_declaration'] is None) == (value['resolution_report_sha256'] is None),
            'Original optional resolution presence differs')
    if package.DISPOSITION in files:
        _disposition(files[package.DISPOSITION], value, receipt)
    clientop.ws.exact_names(root, names)
    require(batch._private_bytes(root / package.RECEIPT, package.LIMITS[package.RECEIPT]) == raw_receipt
            and all(batch._private_bytes(root / name, package.LIMITS[name]) == raw
                    for name, raw in files.items()), 'Retained package changed during byte verification')
    result = {'format': FORMAT, 'package_sha256': expected, 'brief_sha256': receipt['brief_sha256'],
              'manifest_bytes_sha256': receipt['manifest_bytes_sha256'],
              'disposition_sha256': receipt['disposition_sha256'],
              'verified_file_count': len(files), 'verified_files': rows,
              'retained_receipt_and_artifact_bytes_verified': True,
              'internal_brief_and_disposition_bindings_checked': True,
              'receipt_declares_original_source_reproduction': receipt['original_retained_sources_reproduced'],
              'original_retained_sources_reproduced_in_this_operation': False,
              'html_rerendered_in_this_operation': False, 'receipt_truth_independently_verified': False,
              'safe_html_rendering_independently_verified': False,
              'actual_billed_cost_verified': False, 'semantic_correctness_independently_verified': False,
              'decision_authority_verified': False, 'provider_ranking_established': False,
              'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Package inspection exceeds byte budget')
    return result


def inspect(root, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Explicit private retained package inspection required')
    root = clientop._root(root, verify=True)
    return _read(root, expected)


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
            'Retained package inspection differs from exact reproduction')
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
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Package inspection refused; inspect exact retained receipt and artifact bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
