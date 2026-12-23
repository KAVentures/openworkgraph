"""Exact bounded row-reference resolution for normalized checkpoint evidence.

The caller supplies rows from a verified normalized context. References
may request lookup or verification of an independently recorded exact
row digest. A missing row in a bounded context is not evidence that the
underlying measurement is unavailable. This module has no network or
repository dependencies and does not evaluate any semantic claim.
"""
from hashlib import sha256
import json
import re

from . import checkpoint_evidence_context as codec

MAX_REFERENCES = 64
MAX_RESULT_BYTES = 512 * 1024
KINDS = ('measurement', 'predicate')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, low, high):
    _require(type(value) is int and low <= value <= high,
             'Invalid bounded evidence reference integer')
    return value


def _pin(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _index(rows, field, allowed):
    _require(type(rows) is list, 'Exact verified evidence row population required')
    result = {}
    for row in rows:
        _require(type(row) is dict and type(row.get(field)) is int
                 and row[field] in allowed and row[field] not in result,
                 'Exact distinct verified evidence row identities required')
        result[row[field]] = row
    return result


def selection(requests, target_count, target_queries):
    """Validate an explicit ordered reference population without guessing."""
    _integer(target_count, 1, 1000000)
    _require(type(target_queries) is list and 1 <= len(target_queries) <= codec.MAX_QUERIES
             and all(type(n) is int and 1 <= n <= codec.MAX_QUERIES for n in target_queries)
             and target_queries == sorted(set(target_queries)),
             'Exact original target query ordinals required')
    _require(isinstance(requests, (tuple, list)) and 1 <= len(requests) <= MAX_REFERENCES,
             'Explicit bounded evidence reference population required')
    result = []
    seen = set()
    for item in requests:
        _require(isinstance(item, (tuple, list)) and len(item) == 3,
                 'Exact evidence reference kind, ordinal and optional digest required')
        kind, ordinal, expected = item
        _require(kind in KINDS and (expected is None or _pin(expected)),
                 'Invalid evidence reference kind or independent row digest')
        if kind == 'measurement':
            _integer(ordinal, 1, target_count)
        else:
            _require(type(ordinal) is int and ordinal in target_queries,
                     'Predicate reference must belong to the explicit target')
        key = kind, ordinal
        _require(key not in seen, 'Duplicate explicit evidence reference refused')
        seen.add(key)
        result.append((kind, ordinal, expected))
    return result


def resolve(rows, predicates, target_count, target_queries, requests, maximum=MAX_RESULT_BYTES):
    """Return exact resolved rows, or explicit omitted-context status.

    Expected digests are never accepted for missing rows. An unpinned
    lookup may return an omitted-context result; it is not a successful
    evidence citation. The caller separately authenticates source context.
    """
    _integer(maximum, 1, MAX_RESULT_BYTES)
    requests = selection(requests, target_count, target_queries)
    measurements = _index(rows, 'target_scope_ordinal', range(1, target_count+1))
    catalog = None if predicates is None else _index(predicates, 'query_ordinal', target_queries)
    if catalog is not None:
        _require(set(catalog) == set(target_queries), 'Included catalog must cover exact target predicates')
    result = []
    used = 2
    for kind, ordinal, expected in requests:
        row = measurements.get(ordinal) if kind == 'measurement' else (
            None if catalog is None else catalog[ordinal])
        if row is None:
            _require(expected is None, 'Expected row digest cannot be verified outside retained context')
            entry = {
                'reference_kind': kind, 'ordinal': ordinal,
                'reference_state': 'outside_retained_measurement_range_or_filter' if kind == 'measurement'
                                   else 'predicate_catalog_not_disclosed',
                'evidence_status': None, 'row_sha256': None,
                'row_byte_count': None, 'expected_row_sha256': None,
                'independent_row_digest_matched': None, 'row': None,
            }
        else:
            raw = codec.canonical(row)
            actual = sha256(raw).hexdigest()
            _require(expected is None or expected == actual, 'Independently expected row digest differs')
            entry = {
                'reference_kind': kind, 'ordinal': ordinal,
                'reference_state': 'resolved_retained_row', 'evidence_status': row['status'],
                'row_sha256': actual, 'row_byte_count': len(raw),
                'expected_row_sha256': expected,
                'independent_row_digest_matched': None if expected is None else True,
                'row': row,
            }
        used += len(codec.canonical(entry))+(1 if result else 0)
        _require(used <= maximum, 'Exact evidence reference result exceeds explicit byte budget')
        result.append(entry)
    # Copy the result so a consumer cannot mutate the verified inputs.
    raw = codec.canonical(result)
    _require(len(raw) <= maximum, 'Exact evidence reference result exceeds explicit byte budget')
    return json.loads(raw)
