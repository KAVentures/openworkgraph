"""Source-only private customer pilot package manifest.

The manifest binds declarations and optional retained matched cohort snapshots.
It is not a script, an approval, or a request to an external client. Exact
digest meaning is fixed for each role; all source paths remain private.
"""
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-package-manifest.v1'
FORMAT_V2 = 'openworkgraph.delivery-advisory-customer-pilot-package-manifest.v2'
MAX_BYTES = 64 * 1024
REQUIRED = ('specification', 'observations', 'criteria')
OPTIONAL = ('assessment', 'evidence_index', 'cohort_specification', 'cohort_report',
            'bridge_index', 'cost_ledger', 'cost_ledger_evidence_index')
FIELDS_V1 = (*REQUIRED, *OPTIONAL)
OPTIONAL = (*OPTIONAL, 'telemetry_binding')
FIELDS = (*REQUIRED, *OPTIONAL)
MATCHED = ('cohort_specification', 'cohort_report', 'bridge_index')
MEASUREMENT = ('specification', 'observations', 'assessment', 'evidence_index')
LEDGER = ('specification', 'observations', 'cost_ledger', 'cost_ledger_evidence_index')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def binding(role, path, expected):
    require(role in FIELDS, 'Unknown private customer pilot source role')
    return {**scope.pair(path, expected),
            'digest_kind': 'logical' if role == 'cohort_report' else 'canonical_bytes'}


def validate(value, expected):
    matrix.exact(value, ('format', 'manifest_id', 'sources'))
    require(value['format'] in (FORMAT, FORMAT_V2) and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Independent exact customer pilot manifest required')
    matrix.label(value['manifest_id'])
    sources = value['sources']
    fields = FIELDS if value['format'] == FORMAT_V2 else FIELDS_V1
    matrix.exact(sources, fields)
    require(value['format'] != FORMAT_V2 or (sources['telemetry_binding'] is not None
            and sources['evidence_index'] is not None), 'Telemetry-bound package requires original evidence index')
    paths = []
    for role in fields:
        item = sources[role]
        if item is None:
            require(role in OPTIONAL, 'Required private customer pilot source is absent')
            continue
        matrix.exact(item, ('path', 'sha256', 'digest_kind'))
        scope._pair({'path': item['path'], 'sha256': item['sha256']})
        require(item == binding(role, item['path'], item['sha256']), 'Private source digest semantics differ')
        path = Path(item['path'])
        require(path.resolve() == path and not path.is_symlink(),
                'Canonical nonsymlink private source path required')
        paths.append(path)
    require(all(sources[name] is None for name in MATCHED) or
            all(sources[name] is not None for name in MATCHED), 'Complete optional matched cohort source group required')
    require(sources['cost_ledger_evidence_index'] is None or sources['cost_ledger'] is not None,
            'Cost evidence index requires original cost ledger')
    operator._separate(paths)
    return value


def specification(manifest_id, sources):
    sources = deepcopy(sources)
    version = FORMAT_V2 if sources.get('telemetry_binding') is not None else FORMAT
    if version == FORMAT:
        sources.pop('telemetry_binding', None)
    value = {'format': version, 'manifest_id': matrix.label(manifest_id), 'sources': sources}
    return validate(value, digest(value))


def pair(value, role):
    item = value['sources'].get(role)
    return (Path(item['path']), item['sha256']) if item is not None else (None, None)


def arguments(value, roles):
    return tuple(part for role in roles for part in pair(value, role))


def paths(value, exclude=()):
    return tuple(Path(value['sources'][name]['path']) for name in FIELDS
                 if name not in exclude and value['sources'].get(name) is not None)


def identities(value):
    return {name: ({'sha256': item['sha256'], 'digest_kind': item['digest_kind']} if item is not None else None)
            for name, item in value['sources'].items()}
