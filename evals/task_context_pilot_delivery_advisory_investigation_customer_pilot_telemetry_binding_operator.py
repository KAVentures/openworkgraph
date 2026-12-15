"""Bind a fully reproduced telemetry import to later customer-pilot evidence.

The descriptor is private and references exact original source-index,
optional ambiguity selection, and package receipt identities. It cannot
authorize data collection, transmission, execution, or deployment.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_operator as imported
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

BINDING = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-binding.v1'
BINDING_V2 = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-binding.v2'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-binding-report.v1'
PIN = 'advisory_customer_pilot_telemetry_binding_sha256'
MAX_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _pair(path, pin, optional=False):
    if path is None:
        require(optional and pin is None, 'Complete explicit telemetry source binding required')
        return None
    return scope.pair(path, pin)


def _paths(value):
    rows = (value['source_index'], value['selection'], value['import_package'], value.get('selection_history'))
    return [Path(row['path']) for row in rows if row is not None]


def validate(value, expected, spec_pin):
    fields = ('format', 'frozen_specification_sha256', 'source_index', 'selection',
              'import_package', 'observations_bytes_sha256', 'original_evidence_index_bytes_sha256')
    version = value.get('format')
    matrix.exact(value, (*fields, 'selection_history') if version == BINDING_V2 else fields)
    require(version in (BINDING, BINDING_V2) and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES and value['frozen_specification_sha256'] == spec_pin
            and matrix.pin(spec_pin) and matrix.pin(value['observations_bytes_sha256'])
            and matrix.pin(value['original_evidence_index_bytes_sha256']),
            'Exact private telemetry binding required')
    scope._pair(value['source_index'])
    scope._pair(value['import_package'])
    if value['selection'] is not None:
        scope._pair(value['selection'])
    if version == BINDING_V2:
        require(value['selection'] is not None, 'History-backed telemetry binding requires a current selection')
        scope._pair(value['selection_history'])
    paths = _paths(value)
    require(all(path.resolve() == path and not path.is_symlink() for path in paths),
            'Canonical nonsymlink private telemetry source required')
    operator._separate(paths)
    return value


def _reproduce(spec_path, spec_pin, index_path, index_pin, selection_path, selection_pin, root, receipt_pin,
               additional=(), *, history_path=None, history_pin=None):
    require(matrix.pin(receipt_pin), 'Independent retained telemetry package digest required')
    root = clientop._root(root, verify=True)
    files, receipt = imported._values(spec_path, spec_pin, index_path, index_pin,
                                     selection_path, selection_pin, root=root, additional=additional,
                                     history_path=history_path, history_pin=history_pin)
    require(receipt[imported.PIN] == receipt_pin, 'Original telemetry package receipt identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, imported.LIMITS[name]) == data
                for name, data in files.items()), 'Retained telemetry package differs from exact reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return files, receipt


def _author(spec_path, spec_pin, index_path, index_pin, root, receipt_pin,
            selection_path=None, selection_pin=None, target=None, *, history_path=None, history_pin=None):
    files, receipt = _reproduce(spec_path, spec_pin, index_path, index_pin,
                                selection_path, selection_pin, root, receipt_pin,
                                (Path(target),) if target is not None else (),
                                history_path=history_path, history_pin=history_pin)
    result = {'format': BINDING_V2 if history_path is not None else BINDING, 'frozen_specification_sha256': spec_pin,
              'source_index': _pair(index_path, index_pin), 'selection': _pair(selection_path, selection_pin, True),
              'import_package': _pair(root, receipt_pin),
              'observations_bytes_sha256': receipt['observations_bytes_sha256'],
              'original_evidence_index_bytes_sha256': receipt['evidence_index_bytes_sha256']}
    if history_path is not None:
        result['selection_history'] = _pair(history_path, history_pin)
    validate(result, digest(result), spec_pin)
    return {'binding': result, 'binding_bytes_sha256': digest(result),
            'original_normalized_sources_reproduced': True, 'execution_authorized': False}


def author(*args, confirmed=False, history_path=None, history_pin=None):
    require(confirmed is True, 'Explicit private telemetry binding authoring required')
    return _author(*args, history_path=history_path, history_pin=history_pin)


def export_binding(*args, target, expected, confirmed=False, history_path=None, history_pin=None):
    require(confirmed is True and matrix.pin(expected), 'Independent private telemetry binding preview required')
    result = _author(*args, target=target, history_path=history_path, history_pin=history_pin)
    require(result['binding_bytes_sha256'] == expected, 'Original telemetry binding preview changed')
    operator._save(target, canonical(result['binding']), MAX_BYTES)
    return result


def _values(spec_path, spec_pin, binding_path, binding_pin, observations_path, observations_pin,
            evidence_path, evidence_pin, *, additional=()):
    raw, value = operator._canonical_file(binding_path, binding_pin, MAX_BYTES)
    validate(value, binding_pin, spec_pin)
    require(value['observations_bytes_sha256'] == observations_pin,
            'Customer observations differ from original imported telemetry')
    root = Path(value['import_package']['path'])
    index = value['source_index']
    selection = value['selection']
    history = value.get('selection_history')
    # The original observation and evidence index may be used directly from
    # their expected filenames inside the retained import root. No other
    # nested protected source or output is allowed.
    protected = [Path(p) for p in (binding_path, observations_path, evidence_path, *additional)]
    operator._separate([Path(spec_path), *protected])
    permitted = {root / imported.OBSERVATIONS, root / imported.EVIDENCE_INDEX}
    excluded = {Path(p) for p in (observations_path, evidence_path) if Path(p) in permitted}
    extra = tuple(p for p in protected if p not in excluded)
    files, receipt = _reproduce(spec_path, spec_pin, Path(index['path']), index['sha256'],
                                Path(selection['path']) if selection else None,
                                selection['sha256'] if selection else None,
                                root, value['import_package']['sha256'], extra,
                                history_path=Path(history['path']) if history else None,
                                history_pin=history['sha256'] if history else None)
    require(receipt['observations_bytes_sha256'] == observations_pin
            and receipt['evidence_index_bytes_sha256'] == value['original_evidence_index_bytes_sha256'],
            'Reproduced telemetry output identities differ')
    observed_raw, observed = operator._canonical_file(observations_path, observations_pin, pilot.MAX_BYTES)
    require(observed_raw == files[imported.OBSERVATIONS], 'Customer observations differ from exact import bytes')
    evidence_raw, evidence = operator._canonical_file(evidence_path, evidence_pin, custody.MAX_INDEX_BYTES)
    original = client.decode(files[imported.EVIDENCE_INDEX], custody.MAX_INDEX_BYTES)
    require(canonical(original) == files[imported.EVIDENCE_INDEX]
            and evidence['frozen_specification_sha256'] == spec_pin
            and evidence['observations_bytes_sha256'] == observations_pin,
            'Customer evidence index does not bind original imported observations')
    matrix.exact(evidence, ('format', 'frozen_specification_sha256', 'observations_bytes_sha256',
                            'assessment_declaration_bytes_sha256', 'artifacts'))
    require(evidence['format'] == custody.INDEX, 'Original customer evidence index format differs')
    entries = evidence['artifacts']
    require(isinstance(entries, list) and len({row['evidence_bytes_sha256'] for row in entries}) == len(entries),
            'Repeated customer evidence index digest')
    by_pin = {row['evidence_bytes_sha256']: row for row in entries}
    for row in original['artifacts']:
        require(by_pin.get(row['evidence_bytes_sha256']) == row,
                'Customer evidence index dropped or substituted original telemetry source path')
    require(operator._canonical_file(binding_path, binding_pin, MAX_BYTES)[0] == raw
            and operator._canonical_file(observations_path, observations_pin, pilot.MAX_BYTES)[0] == observed_raw
            and operator._canonical_file(evidence_path, evidence_pin, custody.MAX_INDEX_BYTES)[0] == evidence_raw,
            'Original telemetry binding or imported observation evidence changed')
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'telemetry_binding_bytes_sha256': binding_pin,
              'telemetry_package_sha256': receipt[imported.PIN],
              'telemetry_catalog_sha256': receipt['telemetry_catalog_sha256'],
              'telemetry_import_sha256': receipt['telemetry_import_sha256'],
              'observations_bytes_sha256': observations_pin,
              'original_evidence_index_bytes_sha256': receipt['evidence_index_bytes_sha256'],
              'customer_evidence_index_bytes_sha256': evidence_pin,
              'original_imported_evidence_path_count': len(original['artifacts']),
              'original_normalized_sources_reproduced': True,
              'original_imported_evidence_paths_preserved': True,
              'source_system_identity_verified': False, 'source_truth_verified': False,
              'reviewer_identity_verified': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    if 'telemetry_derivations_sha256' in receipt:
        result['telemetry_derivations_sha256'] = receipt['telemetry_derivations_sha256']
        result['reproduced_trial_usage_derivative_count'] = receipt['reproduced_trial_usage_derivative_count']
        result['distinct_emitted_original_trial_result_count'] = receipt['distinct_emitted_original_trial_result_count']
        result['all_declared_derivative_packages_reproduced'] = True
        result['undisclosed_copies_in_ordinary_csv_excluded'] = False
    if receipt['format'] == imported.FORMAT_V3:
        result['selection_history_index_bytes_sha256'] = receipt['selection_history_index_bytes_sha256']
        result['selection_history_sha256'] = receipt['selection_history_sha256']
        result['reproduced_selection_revision_count'] = receipt['reproduced_selection_revision_count']
        result['all_declared_revision_packages_reproduced'] = True
        result['historical_completeness_verified'] = False
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private telemetry binding report exceeds budget')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private telemetry binding verification required')
    return _values(*args)


def export(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private binding report preview required')
    result = _values(*args, additional=(Path(target),))
    require(result[PIN] == expected, 'Original telemetry binding report preview changed')
    operator._save(target, canonical(result), MAX_BYTES)
    return result


def verify(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private retained binding report required')
    result = _values(*args, additional=(Path(target),))
    require(result[PIN] == expected and batch._private_bytes(target, MAX_BYTES) == canonical(result),
            'Retained telemetry binding report differs')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author', 'export-binding', 'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--specification', type=Path, required=True)
        p.add_argument('--specification-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        roles = ('source-index', 'import-package', 'selection', 'selection-history') if operation in ('author', 'export-binding') else (
            'binding', 'observations', 'evidence-index')
        for role in roles:
            p.add_argument('--' + role, type=Path, required=role not in ('selection', 'selection-history'))
            p.add_argument('--' + role + '-sha256', required=role not in ('selection', 'selection-history'))
        if operation.startswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256)
        if a.operation in ('author', 'export-binding'):
            args = (*args, a.source_index, a.source_index_sha256, a.import_package, a.import_package_sha256,
                    a.selection, a.selection_sha256)
            history_args = {'history_path': a.selection_history, 'history_pin': a.selection_history_sha256}
            if a.operation == 'author':
                result = author(*args, confirmed=True, **history_args)
            else:
                result = export_binding(*args, target=a.output, expected=a.expected_sha256, confirmed=True, **history_args)
            pin = result['binding_bytes_sha256']
        else:
            args = (*args, a.binding, a.binding_sha256, a.observations, a.observations_sha256,
                    a.evidence_index, a.evidence_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                action = export if a.operation == 'export' else verify
                result = action(*args, target=a.output, expected=a.expected_sha256, confirmed=True)
            pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Telemetry binding refused; inspect exact original import and customer evidence sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
