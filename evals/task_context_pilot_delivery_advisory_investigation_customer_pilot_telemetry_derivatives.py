"""Explicit trial-usage derivation custody in a normalized telemetry import.

Version two of the source index distinguishes an ordinary declared CSV
from a retained advisory-trial derivative. The latter is reproduced from
its original pinned sources. Across declared derivatives, one exact
client result may contribute to at most one imported usage population.
Ordinary CSV data remains untrusted and may contain undisclosed copies.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_trial_usage_binding_operator as bindingop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-telemetry-derivations.v1'
PIN = 'advisory_customer_pilot_telemetry_derivations_sha256'
MAX_BYTES = 4 * 1024 * 1024
KINDS = ('declared_csv', 'retained_trial_usage_derivative')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def derived_source(label, path, expected, descriptor, descriptor_pin):
    return {'source_label': matrix.label(label), **scope.pair(path, expected),
            'source_kind': KINDS[1], 'derivative_binding': scope.pair(descriptor, descriptor_pin)}


def versioned_source(row):
    """Preserve old source binding semantics while making classification explicit."""
    if 'source_kind' in row:
        return row.copy()
    matrix.exact(row, ('source_label', 'path', 'sha256'))
    return {**row, 'source_kind': KINDS[0], 'derivative_binding': None}


def descriptor_paths(rows):
    paths = []
    for row in rows:
        binding = row.get('derivative_binding')
        if binding is not None:
            paths.append(Path(binding['path']))
    return paths


def validate_row(row, versioned):
    fields = ('source_label', 'path', 'sha256')
    matrix.exact(row, (*fields, 'source_kind', 'derivative_binding') if versioned else fields)
    if not versioned:
        return
    require(row['source_kind'] in KINDS, 'Explicit normalized source classification required')
    binding = row['derivative_binding']
    if row['source_kind'] == KINDS[0]:
        require(binding is None, 'Ordinary declared CSV cannot bind an undisclosed derivative descriptor')
        return
    scope._pair(binding)
    path = Path(binding['path'])
    require(path.resolve() == path and not path.is_symlink(),
            'Canonical nonsymlink private derivative descriptor required')


def _report(spec_path, spec_pin, rows, protected):
    descriptors = descriptor_paths(rows)
    paths = [Path(row['path']) for row in rows]
    operator._separate([*protected, *paths, *descriptors])
    used = set()
    reports = []
    for row in rows:
        binding = row.get('derivative_binding')
        if binding is None:
            continue
        csv_path = Path(row['path'])
        binding_path = Path(binding['path'])
        # Only the expected derivative's CSV and its own descriptor can
        # be handled by the dedicated source reproduction. All other
        # declared sources and destinations remain protected.
        other = tuple(p for p in (*protected, *paths, *descriptors)
                      if p not in (csv_path, binding_path))
        result = bindingop._values(spec_path, spec_pin, binding_path, binding['sha256'],
                                  csv_path, row['sha256'], additional=other)
        pins = {item['client_result_sha256'] for item in result['emitted_original_trials']}
        require(not used.intersection(pins), 'Exact original trial result reused across declared derivatives')
        used.update(pins)
        reports.append({'source_label': row['source_label'], 'normalized_csv_bytes_sha256': row['sha256'],
                        'derivative_binding_bytes_sha256': binding['sha256'], 'reproduction': result})
    value = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
             'declared_normalized_source_count': len(rows),
             'ordinary_declared_csv_count': len(rows) - len(reports),
             'reproduced_trial_usage_derivative_count': len(reports),
             'distinct_emitted_original_trial_result_count': len(used),
             'derivatives': reports,
             'all_declared_derivative_packages_reproduced': True,
             'duplicate_exact_result_excluded_across_declared_derivatives': True,
             'undisclosed_copies_in_ordinary_csv_excluded': False,
             'independent_source_count_established': False,
             'source_truth_verified': False, 'provider_usage_independently_verified': False,
             'provider_contacted': False, 'deployment_approved': False,
             'execution_authorized': False, 'external_distribution_authorized': False}
    value[PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private telemetry derivative report exceeds byte budget')
    return value


def reproduce(spec_path, spec_pin, rows, protected):
    """Require the actual original derivation, not a caller-supplied receipt."""
    require(any(row.get('derivative_binding') is not None for row in rows),
            'Versioned derivative import must contain at least one declared derivative')
    return _report(spec_path, spec_pin, rows, tuple(Path(p) for p in protected))
