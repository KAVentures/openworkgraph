"""Retain explicit human disposition against a reproduced private pilot package.

Original sources and the original package remain immutable. A revision only
replaces the disposition declaration binding in a new source manifest.
Nothing here authorizes deployment or performs external transmission.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_pilot_review_package_operator as package
from . import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-pilot-package-review-revision.v1'
PIN = 'advisory_pilot_package_review_revision_sha256'
MAX_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _original(manifest_path, manifest_pin, root, expected, additional=()):
    raw, value = operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)
    manifest.validate(value, manifest_pin)
    files, receipt = package._retained(manifest_path, manifest_pin, root, expected, additional)
    original = client.decode(files[package.BRIEF], brief.MAX_BYTES)
    brief._brief(original, receipt['brief_sha256'])
    require(canonical(original) == files[package.BRIEF]
            and receipt['manifest_bytes_sha256'] == manifest_pin
            and operator._canonical_file(manifest_path, manifest_pin, manifest.MAX_BYTES)[0] == raw,
            'Original package and source manifest differ')
    return value, original, receipt


def _template(args, owner, additional=()):
    _, value, receipt = _original(*args, additional=additional)
    declared = brief.declaration(value, receipt['brief_sha256'], owner)
    return {'declaration': declared, 'declaration_bytes_sha256': digest(declared),
            'original_package_sha256': receipt[package.PIN],
            'original_review_brief_sha256': receipt['brief_sha256'],
            'original_sources_reproduced': True, 'deployment_approved': False,
            'execution_authorized': False, 'external_distribution_authorized': False}


def preview_template(*args, confirmed=False):
    require(confirmed is True and len(args) == 5, 'Explicit private package review template required')
    return _template(args[:-1], args[-1])


def export_template(*args, confirmed=False):
    require(confirmed is True and len(args) == 7 and matrix.pin(args[-1]),
            'Independent private package review template preview required')
    sources, owner, target, expected = args[:4], args[4], Path(args[5]), args[6]
    result = _template(sources, owner, (target,))
    require(result['declaration_bytes_sha256'] == expected, 'Original package review template changed')
    operator._save(target, canonical(result['declaration']), brief.MAX_DECLARATION_BYTES)
    return expected


def revise(original, original_pin, new_path, new_pin):
    """Pure source-binding revision; all non-disposition roles remain identical."""
    manifest.validate(original, original_pin)
    binding = manifest.binding('disposition_declaration', new_path, new_pin)
    prior = original['sources']['disposition_declaration']
    require(prior is None or (prior['sha256'] != new_pin and prior['path'] != binding['path']),
            'New distinct immutable disposition declaration required')
    sources = deepcopy(original['sources'])
    sources['disposition_declaration'] = binding
    value = manifest.specification(original['declared_manifest_id'], sources)
    require(all(value['sources'][name] == original['sources'][name]
                for name in manifest.FIELDS if name != 'disposition_declaration'),
            'Non-disposition manifest source changed')
    return value


def _values(args, declaration_path, declaration_pin, target=None):
    raw, declaration = operator._canonical_file(declaration_path, declaration_pin, brief.MAX_DECLARATION_BYTES)
    extra = (Path(declaration_path), *((Path(target),) if target is not None else ()))
    original, value, receipt = _original(*args, additional=extra)
    report = brief.disposition(value, receipt['brief_sha256'], declaration, declaration_pin)
    revised = revise(original, args[1], declaration_path, declaration_pin)
    result = {'format': FORMAT, 'original_manifest_bytes_sha256': args[1],
              'original_package_sha256': receipt[package.PIN],
              'original_review_brief_sha256': receipt['brief_sha256'],
              'previous_disposition_sha256': receipt['disposition_sha256'],
              'new_disposition_declaration_bytes_sha256': declaration_pin,
              'new_disposition_report_sha256': report[brief.DECISION_PIN],
              'new_manifest_bytes_sha256': digest(revised),
              'disposition_state_counts': report['disposition_state_counts'],
              'original_sources_reproduced': True, 'non_disposition_manifest_sources_unchanged': True,
              'original_package_modified': False, 'decision_authority_verified': False,
              'new_package_generated': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES
            and operator._canonical_file(declaration_path, declaration_pin, brief.MAX_DECLARATION_BYTES)[0] == raw,
            'Private package review revision exceeds budget or original declaration changed')
    return revised, result


def preview_revision(*args, confirmed=False):
    require(confirmed is True and len(args) == 6, 'Explicit private package disposition revision required')
    return _values(args[:4], *args[4:])[1]


def export_revision(*args, confirmed=False):
    require(confirmed is True and len(args) == 8 and matrix.pin(args[-1]),
            'Independent private package disposition revision preview required')
    revised, result = _values(args[:4], args[4], args[5], args[6])
    require(result[PIN] == args[7], 'Original package review revision preview changed')
    operator._save(args[6], canonical(revised), manifest.MAX_BYTES)
    return result


def verify_revision(*args, confirmed=False):
    require(confirmed is True and len(args) == 8 and matrix.pin(args[-1]),
            'Independent retained package disposition revision required')
    revised, result = _values(args[:4], args[4], args[5], args[6])
    require(result[PIN] == args[7] and batch._private_bytes(args[6], manifest.MAX_BYTES) == canonical(revised),
            'Retained revised manifest differs from exact original package and disposition')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview-template', 'export-template', 'preview-revision', 'export-revision', 'verify-revision'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('manifest', 'package-root'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('-template'):
            p.add_argument('--owner-label', required=True)
        else:
            p.add_argument('--disposition-declaration', type=Path, required=True)
            p.add_argument('--disposition-declaration-sha256', required=True)
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    original = (a.manifest, a.manifest_sha256, a.package_root, a.package_root_sha256)
    try:
        if a.operation == 'preview-template':
            result = preview_template(*original, a.owner_label, confirmed=True)
            pin = result['declaration_bytes_sha256']
        elif a.operation == 'export-template':
            pin = export_template(*original, a.owner_label, a.output, a.expected_sha256, confirmed=True)
            result = {'declaration_bytes_sha256': pin}
        else:
            args = (*original, a.disposition_declaration, a.disposition_declaration_sha256)
            if a.operation == 'preview-revision':
                result = preview_revision(*args, confirmed=True)
            else:
                action = export_revision if a.operation == 'export-revision' else verify_revision
                result = action(*args, a.output, a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Package review refused; inspect exact original package and disposition declaration custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
