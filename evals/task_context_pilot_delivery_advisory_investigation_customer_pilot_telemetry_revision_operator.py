"""Apply an explicit immutable selection revision against original telemetry.

The original declaration, patch and new declaration remain distinct.
A package receipt binds the revised declaration and reason-free transition
report; original private revision reasons remain in the pinned patch.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry_revision as revision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-revision-package.v1'
PIN = 'advisory_customer_pilot_telemetry_revision_package_sha256'
SELECTION = 'revised-selection.json'
REPORT = 'selection-revision.json'
RECEIPT = 'package-receipt.json'
LIMITS = {SELECTION: telemetry.MAX_BYTES, REPORT: revision.MAX_BYTES, RECEIPT: 32 * 1024}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def package_files(spec_pin, index_pin, catalog_pin, previous_pin, patch_pin, revised, report):
    files = {SELECTION: canonical(revised), REPORT: canonical(report)}
    receipt = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
               'source_index_bytes_sha256': index_pin, 'telemetry_catalog_sha256': catalog_pin,
               'previous_selection_bytes_sha256': previous_pin, 'patch_bytes_sha256': patch_pin,
               'revised_selection_bytes_sha256': report['revised_selection_bytes_sha256'],
               'selection_revision_sha256': report[revision.PIN],
               'previous_observations_bytes_sha256': report['previous_observations_bytes_sha256'],
               'revised_observations_bytes_sha256': report['revised_observations_bytes_sha256'],
               'files': [{'name': name, 'byte_count': len(data), 'bytes_sha256': sha256(data).hexdigest()}
                         for name, data in files.items()],
               'original_normalized_sources_reproduced': True, 'previous_selection_overwritten': False,
               'source_truth_verified': False, 'deployment_approved': False, 'execution_authorized': False,
               'external_distribution_authorized': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(data) <= LIMITS[name] for name, data in files.items()),
            'Private selection revision package exceeds byte budget')
    return files, receipt


def _values(spec_path, spec_pin, index_path, index_pin, previous_path, previous_pin,
            patch_path, patch_pin, root=None):
    protected = tuple(Path(p) for p in (previous_path, patch_path, root) if p is not None)
    material = imported._material(spec_path, spec_pin, index_path, index_pin, protected)
    spec, catalog = material[1], material[-1]
    previous_raw, previous = operator._canonical_file(previous_path, previous_pin, telemetry.MAX_BYTES)
    patch_raw, patch = operator._canonical_file(patch_path, patch_pin, revision.MAX_BYTES)
    revised, report = revision.apply(spec, spec_pin, catalog, catalog[telemetry.CATALOG_PIN],
                                     previous, previous_pin, patch, patch_pin)
    files, receipt = package_files(spec_pin, index_pin, catalog[telemetry.CATALOG_PIN], previous_pin, patch_pin, revised, report)
    imported._recheck(spec_path, spec_pin, index_path, index_pin, material)
    require(operator._canonical_file(previous_path, previous_pin, telemetry.MAX_BYTES)[0] == previous_raw
            and operator._canonical_file(patch_path, patch_pin, revision.MAX_BYTES)[0] == patch_raw,
            'Original selection or patch changed during reproduction')
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private selection revision preview required')
    return _values(*args)[1]


def export(*args, root, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private revision preview required')
    root = clientop._root(root)
    files, receipt = _values(*args, root=root)
    require(receipt[PIN] == expected, 'Original selection revision preview changed')
    root.mkdir(mode=0o700)
    for name, data in files.items():
        operator._save(root / name, data, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Exported selection revision differs')
    return receipt


def verify(*args, root, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained revision receipt required')
    root = clientop._root(root, verify=True)
    files, receipt = _values(*args, root=root)
    require(receipt[PIN] == expected, 'Retained selection revision identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == data for name, data in files.items()),
            'Retained selection revision differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def _patch_template(spec_path, spec_pin, index_path, index_pin, previous_path, previous_pin,
                    revision_id, target=None):
    protected = tuple(Path(p) for p in (previous_path, target) if p is not None)
    material = imported._material(spec_path, spec_pin, index_path, index_pin, protected)
    spec, catalog = material[1], material[-1]
    raw, previous = operator._canonical_file(previous_path, previous_pin, telemetry.MAX_BYTES)
    telemetry._selections(spec, spec_pin, catalog, catalog[telemetry.CATALOG_PIN], previous, previous_pin)
    matrix.label(revision_id)
    value = {'format': revision.PATCH, 'frozen_specification_sha256': spec_pin,
             'telemetry_catalog_sha256': catalog[telemetry.CATALOG_PIN],
             'previous_selection_bytes_sha256': previous_pin, 'revision_id': revision_id, 'changes': []}
    # A template is deliberately not yet a valid patch. The original
    # decision pins and candidate roster pins are returned for authoring.
    fields = [{'occurrence_id': row['occurrence_id'], 'role': row['role'],
               'candidate_roster_sha256': row['candidate_roster_sha256'],
               'previous_decision_sha256': digest(row), 'current_state': row['state'],
               'current_selected_candidate_sha256': row['selected_candidate_sha256']}
              for row in previous['fields']]
    imported._recheck(spec_path, spec_pin, index_path, index_pin, material)
    require(operator._canonical_file(previous_path, previous_pin, telemetry.MAX_BYTES)[0] == raw,
            'Original private selection changed during patch authoring')
    return {'template': value, 'template_bytes_sha256': digest(value),
            'eligible_field_count': len(fields), 'eligible_fields': fields,
            'template_requires_explicit_changes': True, 'execution_authorized': False}


def template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private revision template required')
    return _patch_template(*args)


def export_template(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private revision template preview required')
    result = _patch_template(*args, target=target)
    require(result['template_bytes_sha256'] == expected, 'Original revision template preview changed')
    operator._save(target, canonical(result['template']), revision.MAX_BYTES)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('template', 'export-template', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        roles = ('specification', 'source-index', 'previous-selection')
        if not operation.endswith('template'):
            roles = (*roles, 'patch')
        for role in roles:
            p.add_argument('--' + role, type=Path, required=True)
            p.add_argument('--' + role + '-sha256', required=True)
        if operation.endswith('template'):
            p.add_argument('--revision-id', required=True)
        if operation == 'export-template':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output-root', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256, a.source_index, a.source_index_sha256,
                a.previous_selection, a.previous_selection_sha256)
        if a.operation == 'template':
            result = template(*args, a.revision_id, confirmed=True)
            pin = result['template_bytes_sha256']
        elif a.operation == 'export-template':
            result = export_template(*args, a.revision_id, target=a.output,
                                     expected=a.expected_sha256, confirmed=True)
            pin = result['template_bytes_sha256']
        else:
            args = (*args, a.patch, a.patch_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, root=a.output_root, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Selection revision refused; inspect exact original telemetry, selection and patch.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
