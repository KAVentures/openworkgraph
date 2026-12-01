"""Verify an ordered immutable selection revision history against one catalog.

A history is an explicit private inventory, not evidence that every
historical decision has been disclosed. Every retained package must
reproduce the previous exact selection and original patch. The newest
selection cannot be silently substituted. Reopened and superseded
decisions remain visible as transitions without copying private reasons.
"""
import argparse
from pathlib import Path
from hashlib import sha256

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_operator as revop
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry_revision as revision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-revision-history-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-revision-history.v1'
PIN = 'advisory_customer_pilot_telemetry_revision_history_sha256'
MAX_REVISIONS = 32
MAX_INDEX_BYTES = 128 * 1024
MAX_BYTES = 8 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def entry(patch_path, patch_pin, root, receipt_pin):
    return {'patch': scope.pair(patch_path, patch_pin),
            'revision_package': scope.pair(root, receipt_pin)}


def specification(spec_pin, index_pin, initial_path, initial_pin, entries):
    value = {'format': INDEX, 'frozen_specification_sha256': spec_pin,
             'source_index_bytes_sha256': index_pin, 'initial_selection': scope.pair(initial_path, initial_pin),
             'revisions': list(entries)}
    validate(value, digest(value), spec_pin, index_pin)
    return value


def validate(value, expected, spec_pin, index_pin):
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'source_index_bytes_sha256',
                         'initial_selection', 'revisions'))
    require(value['format'] == INDEX and value['frozen_specification_sha256'] == spec_pin
            and value['source_index_bytes_sha256'] == index_pin and matrix.pin(spec_pin)
            and matrix.pin(index_pin) and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES, 'Exact private selection history inventory required')
    scope._pair(value['initial_selection'])
    rows = value['revisions']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_REVISIONS,
            'Explicit bounded nonempty selection history required')
    paths = [Path(value['initial_selection']['path'])]
    receipts, patches = set(), set()
    for row in rows:
        matrix.exact(row, ('patch', 'revision_package'))
        scope._pair(row['patch'])
        scope._pair(row['revision_package'])
        require(row['patch']['sha256'] not in patches and row['revision_package']['sha256'] not in receipts,
                'Repeated exact patch or revision package identity')
        patches.add(row['patch']['sha256'])
        receipts.add(row['revision_package']['sha256'])
        paths.extend((Path(row['patch']['path']), Path(row['revision_package']['path'])))
    require(all(path.resolve() == path and not path.is_symlink() for path in paths),
            'Canonical nonsymlink private revision history source required')
    operator._separate(paths)
    return paths


def _receipt(spec_pin, index_pin, catalog_pin, previous_pin, patch_pin, revised, report):
    files = {revop.SELECTION: canonical(revised), revop.REPORT: canonical(report)}
    receipt = {'format': revop.FORMAT, 'frozen_specification_sha256': spec_pin,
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
    receipt[revop.PIN] = digest(receipt)
    files[revop.RECEIPT] = canonical(receipt)
    return files, receipt


def _reproduce(spec, spec_pin, index_pin, catalog, value, *, verify_files=True):
    catalog_pin = catalog[telemetry.CATALOG_PIN]
    initial = value['initial_selection']
    initial_path = Path(initial['path'])
    initial_raw, previous = operator._canonical_file(initial_path, initial['sha256'], telemetry.MAX_BYTES)
    previous_pin = initial['sha256']
    telemetry._selections(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    original = telemetry.project(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    seen_selection = {previous_pin}
    history = []
    retained = [(initial_path, initial_raw, telemetry.MAX_BYTES)]
    seen_ids = set()
    for number, item in enumerate(value['revisions'], 1):
        patch_path = Path(item['patch']['path'])
        patch_pin = item['patch']['sha256']
        raw, patch = operator._canonical_file(patch_path, patch_pin, revision.MAX_BYTES)
        require(patch['revision_id'].casefold() not in seen_ids, 'Repeated declared revision identifier')
        seen_ids.add(patch['revision_id'].casefold())
        revised, report = revision.apply(spec, spec_pin, catalog, catalog_pin, previous, previous_pin, patch, patch_pin)
        files, receipt = _receipt(spec_pin, index_pin, catalog_pin, previous_pin, patch_pin, revised, report)
        root = clientop._root(Path(item['revision_package']['path']), verify=True)
        require(receipt[revop.PIN] == item['revision_package']['sha256'],
                'Revision package receipt differs from exact original selection and patch')
        clientop.ws.exact_names(root, tuple(files))
        if verify_files:
            require(all(batch._private_bytes(root / name, revop.LIMITS[name]) == data
                        for name, data in files.items()), 'Retained revision package differs from exact reproduction')
        retained.append((patch_path, raw, revision.MAX_BYTES))
        retained.extend((root / name, data, revop.LIMITS[name]) for name, data in files.items())
        new_pin = report['revised_selection_bytes_sha256']
        # Reopening an old selection can legitimately reproduce the exact
        # previous bytes. Preserve the recurrence instead of erasing it.
        history.append({'revision_number': number, 'revision_id': patch['revision_id'],
                        'patch_bytes_sha256': patch_pin, 'revision_package_sha256': receipt[revop.PIN],
                        'previous_selection_bytes_sha256': previous_pin,
                        'revised_selection_bytes_sha256': new_pin,
                        'revised_selection_reappears': new_pin in seen_selection,
                        'selection_revision_sha256': report[revision.PIN],
                        'previous_observations_bytes_sha256': report['previous_observations_bytes_sha256'],
                        'revised_observations_bytes_sha256': report['revised_observations_bytes_sha256'],
                        'changed_ambiguous_field_count': report['changed_ambiguous_field_count'],
                        'effective_observation_change_count': report['effective_observation_change_count'],
                        'transitions': report['transitions']})
        seen_selection.add(new_pin)
        previous, previous_pin = revised, new_pin
    for path, data, limit in retained:
        require(batch._private_bytes(path, limit) == data, 'Original selection history artifact changed')
    for item in value['revisions']:
        clientop.ws.exact_names(Path(item['revision_package']['path']), tuple(revop.LIMITS))
    final = telemetry.project(spec, spec_pin, catalog, catalog_pin, previous, previous_pin)
    require(final['original_critical_failure_candidate_field_count'] ==
            original['original_critical_failure_candidate_field_count'],
            'Original critical failure population changed during history')
    return history, original, final, previous_pin


def _values(spec_path, spec_pin, index_path, index_pin, history_path, history_pin, target=None):
    raw, value = operator._canonical_file(history_path, history_pin, MAX_INDEX_BYTES)
    paths = validate(value, history_pin, spec_pin, index_pin)
    protected = (Path(history_path), *paths, *((Path(target),) if target is not None else ()))
    material = imported._material(spec_path, spec_pin, index_path, index_pin, protected)
    spec, catalog = material[1], material[-1]
    history, initial, final, final_pin = _reproduce(spec, spec_pin, index_pin, catalog, value)
    fields = {}
    for step in history:
        for transition in step['transitions']:
            key = (transition['occurrence_id'], transition['role'])
            field = fields.setdefault(key, {'occurrence_id': key[0], 'role': key[1],
                                             'candidate_roster_sha256': transition['candidate_roster_sha256'],
                                             'transitions': []})
            field['transitions'].append({'revision_number': step['revision_number'], **transition})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'source_index_bytes_sha256': index_pin, 'history_index_bytes_sha256': history_pin,
              'telemetry_catalog_sha256': catalog[telemetry.CATALOG_PIN],
              'initial_selection_bytes_sha256': value['initial_selection']['sha256'],
              'latest_selection_bytes_sha256': final_pin,
              'initial_observations_bytes_sha256': initial['observations_bytes_sha256'],
              'latest_observations_bytes_sha256': final['observations_bytes_sha256'],
              'initial_field_state_counts': initial['field_state_counts'],
              'latest_field_state_counts': final['field_state_counts'],
              'revision_count': len(history), 'reappearing_selection_identity_count':
                  sum(row['revised_selection_reappears'] for row in history),
              'total_explicit_field_revision_count': sum(row['changed_ambiguous_field_count'] for row in history),
              'distinct_revised_field_count': len(fields),
              'total_effective_observation_change_count': sum(row['effective_observation_change_count'] for row in history),
              'original_critical_failure_candidate_field_count': initial['original_critical_failure_candidate_field_count'],
              'revisions': history, 'field_histories': list(fields.values()),
              'all_declared_revision_packages_reproduced': True, 'historical_completeness_verified': False,
              'reviewer_identity_verified': False, 'private_revision_reasons_included': False,
              'source_truth_verified': False, 'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Selection revision history report exceeds byte budget')
    imported._recheck(spec_path, spec_pin, index_path, index_pin, material)
    require(operator._canonical_file(history_path, history_pin, MAX_INDEX_BYTES)[0] == raw,
            'Original selection history inventory changed')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private selection history verification required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private history preview required')
    result = _values(*args, target=target)
    require(result[PIN] == expected, 'Original selection history preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent retained selection history digest required')
    result = _values(*args, target=target)
    require(result[PIN] == expected and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained selection history differs from exact reproduction')
    return result


def _author(spec_path, spec_pin, index_path, index_pin, initial_path, initial_pin, entries, target=None):
    value = specification(spec_pin, index_pin, initial_path, initial_pin, entries)
    protected = (*validate(value, digest(value), spec_pin, index_pin),
                 *((Path(target),) if target is not None else ()))
    material = imported._material(spec_path, spec_pin, index_path, index_pin, protected)
    _reproduce(material[1], spec_pin, index_pin, material[-1], value)
    imported._recheck(spec_path, spec_pin, index_path, index_pin, material)
    return {'history_index': value, 'history_index_bytes_sha256': digest(value),
            'declared_revision_packages_reproduced': True, 'execution_authorized': False}


def author(*args, confirmed=False):
    require(confirmed is True, 'Explicit private history inventory authoring required')
    return _author(*args)


def export_index(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private history index preview required')
    result = _author(*args, target=target)
    require(result['history_index_bytes_sha256'] == expected, 'Original selection history inventory preview changed')
    operator._save(target, canonical(result['history_index']), MAX_INDEX_BYTES)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author', 'export-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        roles = ('specification', 'source-index', 'initial-selection') if operation in ('author', 'export-index') else (
            'specification', 'source-index', 'history-index')
        for role in roles:
            p.add_argument('--' + role, type=Path, required=True)
            p.add_argument('--' + role + '-sha256', required=True)
        if operation in ('author', 'export-index'):
            p.add_argument('--revision', nargs=4, action='append', required=True,
                           metavar=('PATCH', 'PATCH_SHA256', 'PACKAGE', 'PACKAGE_SHA256'))
        if operation in ('export-index', 'export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256, a.source_index, a.source_index_sha256)
        if a.operation in ('author', 'export-index'):
            args = (*args, a.initial_selection, a.initial_selection_sha256, [entry(*row) for row in a.revision])
            if a.operation == 'author':
                result = author(*args, confirmed=True)
            else:
                result = export_index(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result['history_index_bytes_sha256']
        else:
            args = (*args, a.history_index, a.history_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Selection history refused; inspect exact ordered original selection and patch custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
