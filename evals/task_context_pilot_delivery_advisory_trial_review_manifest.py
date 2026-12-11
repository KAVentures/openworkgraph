"""Strict declarative source manifest for local pilot review.

Paths and independent digests remain private. A manifest is a source inventory,
not an action script. No command, credentials, destination endpoint, output
path or execution authorization is accepted. Its exact bytes are pinned.
"""
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-pilot-review-manifest.v1'
MAX_BYTES = 64 * 1024
TRIAL_FIELDS = ('source_index', 'specification', 'attempt_index', 'trial_report')
REVIEW_FIELDS = ('selection', 'preparation_root', 'reviewer_index', 'agreement_report',
                 'criteria', 'tariff_roster')
OPTIONAL_FIELDS = ('resolution_declaration', 'disposition_declaration')
FIELDS = (*TRIAL_FIELDS, *REVIEW_FIELDS, *OPTIONAL_FIELDS)
# Logical report digests and byte digests are different contracts. Record
# the meaning explicitly rather than inviting an operator to hash every file.
LOGICAL = ('trial_report', 'preparation_root', 'agreement_report')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def binding(name, path, expected):
    require(name in FIELDS, 'Unknown private pilot source role')
    pair = scope.pair(path, expected)
    return {**pair, 'digest_kind': 'logical' if name in LOGICAL else 'canonical_bytes'}


def validate(value, expected):
    matrix.exact(value, ('format', 'declared_manifest_id', 'sources'))
    require(value['format'] == FORMAT and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Independent exact private pilot manifest required')
    matrix.label(value['declared_manifest_id'])
    sources = value['sources']
    matrix.exact(sources, FIELDS)
    paths = []
    for name in FIELDS:
        item = sources[name]
        if item is None:
            require(name in OPTIONAL_FIELDS, 'Missing required private pilot source')
            continue
        matrix.exact(item, ('path', 'sha256', 'digest_kind'))
        scope._pair({key: item[key] for key in ('path', 'sha256')})
        require(item['digest_kind'] == ('logical' if name in LOGICAL else 'canonical_bytes'),
                'Private pilot source digest meaning differs')
        path = Path(item['path'])
        require(path.resolve() == path and not path.is_symlink(),
                'Canonical nonsymlink private source path required')
        paths.append(path)
    operator._separate(paths)
    return value


def specification(manifest_id, sources):
    value = {'format': FORMAT, 'declared_manifest_id': manifest_id, 'sources': deepcopy(sources)}
    return validate(value, digest(value))


def paths(value, expected):
    validate(value, expected)
    return tuple(Path(value['sources'][name]['path']) for name in FIELDS
                 if value['sources'][name] is not None)


def _pair(item):
    return (Path(item['path']), item['sha256']) if item is not None else (None, None)


def arguments(value, expected):
    """Return only typed, exact source arguments; no flags or shell commands."""
    validate(value, expected)
    sources = value['sources']
    trial = tuple(part for name in TRIAL_FIELDS for part in _pair(sources[name]))
    review = tuple(part for name in (*REVIEW_FIELDS, 'resolution_declaration')
                   for part in _pair(sources[name]))
    return (trial, *review), _pair(sources['disposition_declaration'])


def identities(value, expected):
    validate(value, expected)
    return {name: ({'sha256': item['sha256'], 'digest_kind': item['digest_kind']} if item is not None else None)
            for name, item in value['sources'].items()}
