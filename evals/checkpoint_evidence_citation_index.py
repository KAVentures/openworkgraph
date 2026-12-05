"""Bounded citation indexes for verified normalized evidence contexts.

An external reviewer must not invent or calculate cryptographic row
digests. This module exposes exact precomputed digests for retained
rows only. The caller must independently verify the source context.
The index contains no measurements, predicate definitions or raw text.
"""
from hashlib import sha256

from . import checkpoint_evidence_references as refs
from . import checkpoint_evidence_context as codec

MAX_ROWS = 100
MAX_BYTES = 256 * 1024
FILTERS = ('all', 'supplied', 'unavailable')
COLUMNS = ('kind', 'ordinal', 'status', 'row_sha256', 'row_byte_count')


def _entry(kind, ordinal, row):
    raw = codec.canonical(row)
    status = row.get('status')
    allowed = ('supplied', 'unavailable') if kind == 'predicate' else (
        'supplied', 'population_not_supplied', 'query_not_supplied_for_population',
        'queries_not_jointly_supplied_for_population')
    refs._require(status in allowed, 'Unknown verified evidence availability status')
    return [kind, ordinal, status, sha256(raw).hexdigest(), len(raw)]


def project(rows, predicates, target_count, target_queries, kind, availability,
            offset, limit, maximum=MAX_BYTES):
    """Page exact retained identities; offsets are relative to the chosen filter.

    The complete target denominator is distinct from the number of
    retained rows and from the filtered index denominator. A catalog
    that is not disclosed is not a catalog of unavailable predicates.
    """
    refs._integer(maximum, 1, MAX_BYTES)
    refs._integer(target_count, 1, 1000000)
    refs._integer(limit, 1, MAX_ROWS)
    refs._require(kind in refs.KINDS and availability in FILTERS,
                  'Explicit citation index kind and availability filter required')
    # Validate the target before indexing any user-supplied query list.
    refs.selection([('measurement', 1, None)], target_count, target_queries)
    measurements = refs._index(rows, 'target_scope_ordinal', range(1, target_count+1))
    catalog = None if predicates is None else refs._index(predicates, 'query_ordinal', target_queries)
    if catalog is not None:
        refs._require(set(catalog) == set(target_queries), 'Included catalog must cover exact target predicates')
    table = measurements if kind == 'measurement' else catalog
    target_total = target_count if kind == 'measurement' else len(target_queries)
    retained = {} if table is None else table
    allowed = ('supplied', 'unavailable') if kind == 'predicate' else (
        'supplied', 'population_not_supplied', 'query_not_supplied_for_population',
        'queries_not_jointly_supplied_for_population')
    refs._require(all(row.get('status') in allowed for row in retained.values()),
                  'Unknown verified evidence availability status')
    supplied = sum(row['status'] == 'supplied' for row in retained.values())
    filtered = sorted(ordinal for ordinal, row in retained.items()
                      if availability == 'all' or
                      (row.get('status') == 'supplied') == (availability == 'supplied'))
    refs._integer(offset, 0, len(filtered))
    end = min(offset+limit, len(filtered))
    result = {
        'reference_kind': kind,
        'availability_filter': availability,
        'predicate_catalog_disclosed': catalog is not None,
        'target_reference_count': target_total,
        'retained_reference_count': len(retained),
        'retained_supplied_reference_count': supplied,
        'retained_unavailable_reference_count': len(retained)-supplied,
        'outside_context_reference_count': target_total-len(retained),
        'filtered_reference_count': len(filtered),
        'offset': offset,
        'limit': limit,
        'returned_reference_count': end-offset,
        'next_offset': end if end < len(filtered) else None,
        'columns': list(COLUMNS),
        'references': [_entry(kind, ordinal, retained[ordinal]) for ordinal in filtered[offset:end]],
    }
    refs._require(len(codec.canonical(result)) <= maximum,
                  'Exact citation index page exceeds explicit byte budget')
    return result
