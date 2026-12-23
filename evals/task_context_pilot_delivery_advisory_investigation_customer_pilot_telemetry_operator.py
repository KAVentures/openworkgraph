"""Normalize exact local telemetry exports into frozen pilot observations.

This operator reads only declared private files. It does not retrieve source
system data or execute customer work. The original source index and optional
ambiguity declaration are retained separately; the exported observations,
evidence index and provenance report can feed the existing customer pilot.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot_telemetry as telemetry
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_derivatives as derivatives
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-source-index.v1'
INDEX_V2 = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-source-index.v2'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-package.v1'
FORMAT_V2 = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-package.v2'
FORMAT_V3 = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-package.v3'
PIN = 'advisory_customer_pilot_telemetry_package_sha256'
MAX_INDEX_BYTES = 64 * 1024
OBSERVATIONS = 'observations.json'
EVIDENCE_INDEX = 'evidence-index.json'
CATALOG = 'telemetry-catalog.json'
PROVENANCE = 'telemetry-provenance.json'
DERIVATIONS = 'trial-usage-bindings.json'
HISTORY = 'selection-history.json'
RECEIPT = 'package-receipt.json'
LIMITS = {OBSERVATIONS: pilot.MAX_BYTES, EVIDENCE_INDEX: custody.MAX_INDEX_BYTES,
          CATALOG: telemetry.MAX_BYTES, PROVENANCE: telemetry.MAX_BYTES, DERIVATIONS: derivatives.MAX_BYTES, HISTORY: 8 * 1024 * 1024, RECEIPT: 64 * 1024}
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def binding(label, path, expected):
    return {'source_label': matrix.label(label), **scope.pair(path, expected)}


def source_index(spec, spec_pin, rows):
    rows = list(rows)
    versioned = any(row.get('source_kind') is not None for row in rows)
    if versioned:
        rows = [derivatives.versioned_source(row) for row in rows]
    value = {'format': INDEX_V2 if versioned else INDEX,
             'frozen_specification_sha256': spec_pin, 'sources': rows}
    _index(spec, spec_pin, value, digest(value))
    return value


def _index(spec, spec_pin, value, expected):
    pilot.validate(spec, spec_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'sources'))
    require(value['format'] in (INDEX, INDEX_V2) and value['frozen_specification_sha256'] == spec_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES, 'Exact private normalized source index required')
    rows = value['sources']
    require(isinstance(rows, list) and len(rows) <= telemetry.MAX_SOURCES,
            'Normalized source roster exceeds budget')
    matrix._names(rows, 'source_label')
    seen = set()
    paths = []
    for row in rows:
        derivatives.validate_row(row, value['format'] == INDEX_V2)
        scope._pair({'path': row['path'], 'sha256': row['sha256']})
        require(row['sha256'] not in seen, 'Duplicate normalized source digest')
        seen.add(row['sha256'])
        path = Path(row['path'])
        require(path.resolve() == path and not path.is_symlink(),
                'Canonical nonsymlink normalized source file required')
        paths.append(path)
    if value['format'] == INDEX_V2:
        require(any(row['derivative_binding'] is not None for row in rows),
                'Versioned normalized index requires a declared derivative')
    paths.extend(derivatives.descriptor_paths(rows))
    operator._separate(paths)
    return rows, paths


def _read_sources(rows):
    results = []
    total = 0
    for row in rows:
        remaining = telemetry.MAX_TOTAL_SOURCE_BYTES - total
        require(remaining > 0, 'Combined normalized source byte budget exceeded')
        raw = batch._private_bytes(Path(row['path']), min(telemetry.MAX_SOURCE_BYTES, remaining))
        require(sha256(raw).hexdigest() == row['sha256'], 'Original normalized source bytes differ')
        total += len(raw)
        results.append((row['source_label'], row['sha256'], raw))
    return results


@replay.unchanged_sources
def _material(spec_path, spec_pin, index_path, index_pin, additional=()):
    protected = [Path(p) for p in (spec_path, index_path, *additional)]
    operator._separate(protected)
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)
    index_raw, value = operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)
    rows, paths = _index(spec, spec_pin, value, index_pin)
    operator._separate([*protected, *paths])
    sources = _read_sources(rows)
    catalog = telemetry.catalog(spec, spec_pin, sources)
    # The customer specification is already a source of each derivative.
    # Exclude it from the additional protected list to avoid self-aliasing.
    derived = (derivatives.reproduce(spec_path, spec_pin, rows, protected[1:])
               if value['format'] == INDEX_V2 else None)
    return spec_raw, spec, index_raw, value, sources, derived, catalog


def _recheck(spec_path, spec_pin, index_path, index_pin, material):
    spec_raw, spec, index_raw, value, sources, derived, _ = material
    require(operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)[0] == spec_raw
            and operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)[0] == index_raw
            and _read_sources(value['sources']) == sources,
            'Original normalized sources changed during reproduction')


def author_index(spec_path, spec_pin, rows, *, confirmed=False):
    require(confirmed is True, 'Explicit private normalized source index authoring required')
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)
    value = source_index(spec, spec_pin, rows)
    _, paths = _index(spec, spec_pin, value, digest(value))
    operator._separate([Path(spec_path), *paths])
    require(operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)[0] == spec_raw,
            'Frozen customer specification changed during index authoring')
    return {'source_index': value, 'source_index_bytes_sha256': digest(value),
            'source_artifacts_reproduced': False, 'execution_authorized': False}


def export_index(spec_path, spec_pin, rows, target, expected, *, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private source index preview required')
    result = author_index(spec_path, spec_pin, rows, confirmed=True)
    require(result['source_index_bytes_sha256'] == expected, 'Original normalized source index preview changed')
    _, paths = _index(operator._canonical_file(spec_path, spec_pin, pilot.MAX_BYTES)[1], spec_pin,
                      result['source_index'], expected)
    operator._separate([Path(spec_path), Path(target), *paths])
    operator._save(target, canonical(result['source_index']), MAX_INDEX_BYTES)
    return result


def preview_catalog(spec_path, spec_pin, index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private telemetry catalog reproduction required')
    material = _material(spec_path, spec_pin, index_path, index_pin)
    _recheck(spec_path, spec_pin, index_path, index_pin, material)
    return material[-1]


def _template(spec_path, spec_pin, index_path, index_pin, reviewer, target=None):
    material = _material(spec_path, spec_pin, index_path, index_pin,
                         (Path(target),) if target is not None else ())
    spec, catalog = material[1], material[-1]
    result = telemetry.selection_template(spec, spec_pin, catalog, catalog[telemetry.CATALOG_PIN], reviewer)
    _recheck(spec_path, spec_pin, index_path, index_pin, material)
    return {'template': result, 'template_bytes_sha256': digest(result), 'execution_authorized': False}


def template(*args, confirmed=False):
    require(confirmed is True, 'Explicit private telemetry selection template required')
    return _template(*args)


def export_template(*args, target, expected, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent private selection template preview required')
    result = _template(*args, target=target)
    require(result['template_bytes_sha256'] == expected, 'Original selection template preview changed')
    operator._save(target, canonical(result['template']), telemetry.MAX_BYTES)
    return expected


def _values(spec_path, spec_pin, index_path, index_pin, selection_path=None, selection_pin=None, root=None, *, additional=(), history_path=None, history_pin=None):
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_telemetry_revision_history_operator as historyop

    require((history_path is None) == (history_pin is None), 'Complete optional selection history binding required')
    history_raw, history_value = None, None
    if history_path is not None:
        history_raw, history_value, inventory = historyop.import_inventory(
            history_path, history_pin, spec_pin, index_pin, selection_path, selection_pin)
        additional = tuple(Path(p) for p in (root, *additional) if p is not None) + inventory
    else:
        additional = tuple(Path(p) for p in (selection_path, root, *additional) if p is not None)
    material = _material(spec_path, spec_pin, index_path, index_pin, additional)
    spec, index, catalog = material[1], material[3], material[-1]
    selection_raw, selected = local._optional(selection_path, selection_pin, telemetry.MAX_BYTES)
    provenance = telemetry.project(spec, spec_pin, catalog, catalog[telemetry.CATALOG_PIN], selected, selection_pin)
    observations = provenance['observations']
    observation_pin = provenance['observations_bytes_sha256']
    evidence = custody.template(spec, spec_pin, observations, observation_pin)
    source_paths = {row['sha256']: row['path'] for row in index['sources']}
    for row in evidence['artifacts']:
        require(row['evidence_bytes_sha256'] in source_paths, 'Imported observation lacks exact source path')
        row['path'] = source_paths[row['evidence_bytes_sha256']]
    evidence_pin = digest(evidence)
    custody.validate(spec, spec_pin, observations, observation_pin, evidence, evidence_pin)
    files = {OBSERVATIONS: canonical(observations), EVIDENCE_INDEX: canonical(evidence),
             CATALOG: canonical(catalog), PROVENANCE: canonical(provenance)}
    history = None
    if history_value is not None:
        history = historyop.project(spec, spec_pin, index_pin, catalog, history_value, history_pin)
        require(history['latest_selection_bytes_sha256'] == selection_pin
                and history['latest_observations_bytes_sha256'] == observation_pin,
                'Current imported selection differs from exact latest declared revision')
        files[HISTORY] = canonical(history)
    derived = material[-2]
    if derived is not None:
        files[DERIVATIONS] = canonical(derived)
    receipt = {'format': FORMAT_V3 if history is not None else FORMAT_V2 if derived is not None else FORMAT, 'frozen_specification_sha256': spec_pin,
               'source_index_bytes_sha256': index_pin, 'selection_declaration_bytes_sha256': selection_pin,
               'telemetry_catalog_sha256': catalog[telemetry.CATALOG_PIN],
               'telemetry_import_sha256': provenance[telemetry.PIN],
               'observations_bytes_sha256': observation_pin, 'evidence_index_bytes_sha256': evidence_pin,
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()],
               'original_normalized_source_bytes_reproduced': True,
               'source_system_identity_verified': False, 'source_truth_verified': False,
               'reviewer_identity_verified': False, 'provider_contacted': False,
               'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    if derived is not None:
        receipt['telemetry_derivations_sha256'] = derived[derivatives.PIN]
        receipt['reproduced_trial_usage_derivative_count'] = derived['reproduced_trial_usage_derivative_count']
        receipt['distinct_emitted_original_trial_result_count'] = derived['distinct_emitted_original_trial_result_count']
    if history is not None:
        receipt['selection_history_index_bytes_sha256'] = history_pin
        receipt['selection_history_sha256'] = history[historyop.PIN]
        receipt['reproduced_selection_revision_count'] = history['revision_count']
        receipt['declared_history_complete_in_actual_business_verified'] = False
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(all(0 < len(raw) <= LIMITS[name] for name, raw in files.items()), 'Telemetry package exceeds byte budget')
    _recheck(spec_path, spec_pin, index_path, index_pin, material)
    require((history_path is None or operator._canonical_file(history_path, history_pin, historyop.MAX_INDEX_BYTES)[0] == history_raw)
            and local._optional(selection_path, selection_pin, telemetry.MAX_BYTES)[0] == selection_raw,
            'Original telemetry selection declaration changed')
    return files, receipt


def preview(*args, confirmed=False, history_path=None, history_pin=None):
    require(confirmed is True, 'Explicit private telemetry package preview required')
    return _values(*args, history_path=history_path, history_pin=history_pin)[1]


def export(*args, root, expected, confirmed=False, history_path=None, history_pin=None):
    require(confirmed is True and matrix.pin(expected), 'Independent private telemetry package preview required')
    root = clientop._root(root)
    files, receipt = _values(*args, root=root, history_path=history_path, history_pin=history_pin)
    require(receipt[PIN] == expected, 'Original telemetry package preview changed')
    root.mkdir(mode=0o700)
    for name, raw in files.items():
        operator._save(root / name, raw, LIMITS[name])
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Exported telemetry package differs from exact reproduction')
    return receipt


def verify(*args, root, expected, confirmed=False, history_path=None, history_pin=None):
    require(confirmed is True and matrix.pin(expected), 'Independent retained telemetry package digest required')
    root = clientop._root(root, verify=True)
    files, receipt = _values(*args, root=root, history_path=history_path, history_pin=history_pin)
    require(receipt[PIN] == expected, 'Retained telemetry package identity differs')
    clientop.ws.exact_names(root, tuple(files))
    require(all(batch._private_bytes(root / name, LIMITS[name]) == raw for name, raw in files.items()),
            'Retained telemetry package differs from original source reproduction')
    clientop.ws.exact_names(root, tuple(files))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('author-index', 'export-index', 'catalog', 'template', 'export-template',
                      'preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--specification', type=Path, required=True)
        p.add_argument('--specification-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation.endswith('index'):
            p.add_argument('--source', nargs=3, action='append', metavar=('LABEL', 'PATH', 'SHA256'), default=[])
            p.add_argument('--derived-source', nargs=5, action='append', default=[],
                           metavar=('LABEL', 'CSV', 'CSV_SHA256', 'BINDING', 'BINDING_SHA256'))
        else:
            p.add_argument('--source-index', type=Path, required=True)
            p.add_argument('--source-index-sha256', required=True)
        if operation.endswith('template'):
            p.add_argument('--reviewer-label', required=True)
        if operation in ('preview', 'export', 'verify'):
            p.add_argument('--selection', type=Path)
            p.add_argument('--selection-sha256')
            p.add_argument('--selection-history', type=Path)
            p.add_argument('--selection-history-sha256')
        if operation in ('export-index', 'export-template'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output-root', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.specification, a.specification_sha256)
        if a.operation.endswith('index'):
            rows = [binding(*row) for row in a.source]
            rows.extend(derivatives.derived_source(*row) for row in a.derived_source)
            if a.operation == 'author-index':
                result = author_index(*args, rows, confirmed=True)
            else:
                result = export_index(*args, rows, a.output, a.expected_sha256, confirmed=True)
            pin = result['source_index_bytes_sha256']
        else:
            args = (*args, a.source_index, a.source_index_sha256)
            if a.operation == 'catalog':
                result = preview_catalog(*args, confirmed=True)
                pin = result[telemetry.CATALOG_PIN]
            elif a.operation == 'template':
                result = template(*args, a.reviewer_label, confirmed=True)
                pin = result['template_bytes_sha256']
            elif a.operation == 'export-template':
                pin = export_template(*args, a.reviewer_label, target=a.output,
                                      expected=a.expected_sha256, confirmed=True)
                result = {'template_bytes_sha256': pin}
            else:
                args = (*args, a.selection, a.selection_sha256)
                history_args = {'history_path': a.selection_history, 'history_pin': a.selection_history_sha256}
                if a.operation == 'preview':
                    result = preview(*args, confirmed=True, **history_args)
                else:
                    action = export if a.operation == 'export' else verify
                    result = action(*args, root=a.output_root, expected=a.expected_sha256, confirmed=True, **history_args)
                pin = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else pin)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Telemetry import refused; inspect exact normalized private sources and declaration.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
