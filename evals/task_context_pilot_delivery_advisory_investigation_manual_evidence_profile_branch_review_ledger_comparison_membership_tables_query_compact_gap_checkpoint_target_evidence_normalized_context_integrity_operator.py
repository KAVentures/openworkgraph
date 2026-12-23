"""Inspect a retained normalized evidence context without its original bundle.

An independently recorded receipt digest establishes exact package
identity, not authenticity of historical evidence assertions. Reuse
the bundle's arithmetic and provenance checks on losslessly expanded
rows. Original source identities and original bundle byte counts
remain assertions; the original bundle-backed verify is stronger.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_operator as normalized
from . import task_context_pilot_replay as replay

integrity = normalized.integrity
bundle = normalized.bundle
codec = normalized.codec
single = normalized.single
matrix = normalized.matrix
canonical = normalized.canonical
digest = normalized.digest
require = normalized.require
handoff = normalized.handoff
ranges = integrity.ranges
partial_lineage = integrity.partial_lineage

FORMAT = normalized.FORMAT + '-offline-integrity.v1'
PIN = 'checkpoint_target_evidence_normalized_context_offline_integrity_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
LIMITS = {normalized.CONTEXT: codec.MAX_CONTEXT_BYTES,
          normalized.RECEIPT: normalized.MAX_RECEIPT_BYTES}
CONTEXT_TRUE = (
    'lossless_original_measurement_and_predicate_rows',
    'private_metadata_visible_in_context', 'authoritative_original_source_replay_still_required',
)
CONTEXT_FIELDS = (
    'format', 'bundle_sha256', 'bundle_offline_integrity_sha256',
    *integrity.IDENTITIES, *integrity.DENOMINATORS,
    'target', 'final_packet_sha256s', 'offset', 'returned_row_count',
    'omitted_filtered_rows_before', 'omitted_filtered_rows_after',
    'omitted_by_availability_filter_count', 'next_offset',
    'complete_filtered_target_included', 'complete_unfiltered_target_included',
    'predicate_catalog_included', 'predicate_catalog_sha256',
    'source_page_sha256s', 'catalog_scope', 'tables', 'readme',
    *CONTEXT_TRUE, *normalized.FALSE_FIELDS, normalized.PIN,
)
RECEIPT_TRUE = (
    'canonical_row_round_trip_checked', 'original_bundle_remains_separate_required_evidence',
    'byte_counts_are_not_token_cost_or_quality_measurements',
    'authoritative_original_source_replay_still_required',
)
RECEIPT_FIELDS = (
    'format', 'bundle_sha256', 'bundle_offline_integrity_sha256',
    'normalized_context_sha256', 'normalized_context_bytes_sha256',
    'original_measurement_row_count', 'original_predicate_row_count',
    'normalized_population_count', 'normalized_packet_count',
    'original_canonical_row_tables_byte_count', 'normalized_canonical_tables_byte_count',
    'row_tables_byte_difference', 'original_bundle_total_byte_count',
    'normalized_context_byte_count', 'bundle_to_context_byte_difference',
    'maximum_package_bytes', 'files',
    *RECEIPT_TRUE, *normalized.FALSE_FIELDS, normalized.RECEIPT_PIN,
)
CATALOG_SCOPE_FIELDS = (
    'original_query_count', 'supplied_selection_snapshot_ordinals',
    'missing_selection_snapshot_ordinals', 'target_predicate_definition_count',
    'supplied_target_predicate_definition_count', 'unavailable_target_predicate_definition_count',
)
FALSE_FIELDS = tuple(dict.fromkeys((*normalized.FALSE_FIELDS,
    'underlying_source_bundle_opened_or_replayed',
    'original_bundle_integrity_receipt_reproduced',
    'original_source_page_digests_independently_reproduced',
    'original_bundle_total_byte_count_independently_measured',
    'row_round_trip_against_original_bundle_independently_reproduced',
    'context_creator_identity_verified',
    'context_freshness_verified',
)))


def _receipt(raw, expected):
    value = integrity._pinned(
        raw, expected, normalized.RECEIPT_PIN, normalized.RECEIPT_FORMAT,
        normalized.MAX_RECEIPT_BYTES, RECEIPT_FIELDS, RECEIPT_TRUE, normalized.FALSE_FIELDS)
    require(all(matrix.pin(value[key]) for key in (
        'bundle_sha256', 'bundle_offline_integrity_sha256',
        'normalized_context_sha256', 'normalized_context_bytes_sha256')),
        'Exact asserted normalized context identities required')
    matrix.integer(value['maximum_package_bytes'], 1, normalized.MAX_PACKAGE_BYTES)
    matrix.integer(value['original_bundle_total_byte_count'], 1, bundle.MAX_PACKAGE_BYTES)
    return value


def _context(raw, receipt):
    value = integrity._pinned(
        raw, receipt['normalized_context_sha256'], normalized.PIN, normalized.FORMAT,
        codec.MAX_CONTEXT_BYTES, CONTEXT_FIELDS, CONTEXT_TRUE, normalized.FALSE_FIELDS)
    require(digest(value) == receipt['normalized_context_bytes_sha256']
            and all(value[key] == receipt[key] for key in (
                'bundle_sha256', 'bundle_offline_integrity_sha256'))
            and all(matrix.pin(value[key]) for key in integrity.IDENTITIES)
            and canonical(value['readme']) == canonical(list(normalized.README)),
            'Exact asserted context source identity and fixed interpretation instructions required')
    page_pins = value['source_page_sha256s']
    require(type(page_pins) is list and 1 <= len(page_pins) <= bundle.MAX_PAGES
            and all(matrix.pin(pin) for pin in page_pins)
            and len(set(page_pins)) == len(page_pins),
            'Exact distinct asserted source page identities required')
    return value


def _range(value, rows):
    populations, scopes = integrity._target(value)
    pins = value['final_packet_sha256s']
    require(type(pins) is list and 4 <= len(pins) <= integrity.evidence.coverage.MAX_PACKETS
            and all(matrix.pin(pin) for pin in pins) and len(pins) == len(set(pins)),
            'Exact distinct asserted final packet identities required')
    capacity = integrity.evidence.coverage.MAX_PACKETS-len(pins)
    matrix.integer(value['remaining_packet_capacity'], capacity, capacity)
    count = value['target_measurement_scope_count']
    supplied = matrix.integer(value['target_supplied_measurement_scope_count'], 0, count)
    unavailable = matrix.integer(value['target_unavailable_measurement_scope_count'],
                                 count-supplied, count-supplied)
    total = ranges.filtered_total(value['availability_filter'], supplied, unavailable)
    matrix.integer(value['filtered_row_count'], total, total)
    start = matrix.integer(value['offset'], 0, total)
    returned = matrix.integer(value['returned_row_count'], 0, total-start)
    matrix.integer(len(rows), returned, returned)
    end = start+returned
    require(returned > 0 or start == total, 'Empty normalized context must be terminal')
    page_count = len(value['source_page_sha256s'])
    require((returned == 0 and page_count == 1)
            or (returned > 0 and (returned+integrity.evidence.MAX_PAGE_ROWS-1)
                // integrity.evidence.MAX_PAGE_ROWS <= page_count <= returned),
            'Asserted source page count cannot cover exact returned range')
    matrix.integer(value['omitted_filtered_rows_before'], start, start)
    matrix.integer(value['omitted_filtered_rows_after'], total-end, total-end)
    matrix.integer(value['omitted_by_availability_filter_count'], count-total, count-total)
    next_offset = end if end < total else None
    require(value['next_offset'] == next_offset
            and (next_offset is None or type(value['next_offset']) is int)
            and value['complete_filtered_target_included'] is (start == 0 and end == total)
            and value['complete_unfiltered_target_included'] is (
                value['availability_filter'] == 'all' and start == 0 and end == total),
            'Exact normalized range omission and continuation metadata required')
    # Reuse the same filtered ordinal feasibility and status checks as
    # actual source pages, but do not claim to reconstruct page headers.
    ranges.check_page({
        **{key: value[key] for key in (
            'offset', 'returned_row_count', 'filtered_row_count', 'target_measurement_scope_count',
            'target_supplied_measurement_scope_count', 'target_unavailable_measurement_scope_count',
            'availability_filter', 'next_offset')},
        'limit': max(1, returned), 'remaining_filtered_row_count': total-end,
        'rows': rows,
    }, (start, max(1, returned), returned), total, value['availability_filter'],
        supplied, unavailable)
    return populations, scopes, supplied, unavailable


def _rows(value, rows, predicates):
    populations, scopes, supplied, unavailable = _range(value, rows)
    seen, denominators, marginals, measurement_suppliers = {}, {}, {}, {}
    supplied_rows = 0
    for row in rows:
        integrity._row(row, value, populations, scopes, seen, denominators, marginals)
        if row['status'] == 'supplied':
            supplied_rows += 1
            ordinals = {item['packet_ordinal'] for item in row['supplying_packets']}
            for ordinal in row['query_ordinals']:
                measurement_suppliers.setdefault(ordinal, set()).update(ordinals)
    missing_rows = len(rows)-supplied_rows
    require(supplied_rows <= supplied and missing_rows <= unavailable,
            'Normalized row availability exceeds original target denominator')
    if value['complete_unfiltered_target_included']:
        require(supplied_rows == supplied and missing_rows == unavailable,
                'Complete normalized target must reproduce availability counts')
    include = value['predicate_catalog_included']
    require(type(include) is bool, 'Explicit normalized catalog inclusion flag required')
    catalog_count = None
    if include:
        require(matrix.pin(value['predicate_catalog_sha256']) and type(predicates) is list,
                'Included normalized catalog requires asserted original identity and rows')
        scope = value['catalog_scope']
        matrix.exact(scope, CATALOG_SCOPE_FIELDS)
        catalog_count = integrity._catalog_rows(
            dict(scope, rows=predicates), value, seen, measurement_suppliers)
    else:
        require(value['predicate_catalog_sha256'] is None and predicates is None
                and value['catalog_scope'] is None, 'Omitted normalized catalog must remain null')
    partial_lineage.check_missing_requests(
        rows, populations, scopes, value['target']['max_populations_per_request'],
        value['target']['maximum_request_count'], complete=missing_rows == unavailable)
    partial_lineage.check_packet_lineage(
        len(value['final_packet_sha256s']), seen, value['target']['maximum_request_count'])
    return supplied_rows, missing_rows, catalog_count


def _account(receipt, raw, tables, rows, predicates):
    original_bytes = len(canonical({'measurements': rows, 'predicates': predicates}))
    table_bytes = len(canonical(tables))
    source_bytes = receipt['original_bundle_total_byte_count']
    for key, expected in (
        ('original_measurement_row_count', len(rows)),
        ('normalized_population_count', len(tables['populations'])),
        ('normalized_packet_count', len(tables['packets'])),
        ('original_canonical_row_tables_byte_count', original_bytes),
        ('normalized_canonical_tables_byte_count', table_bytes),
        ('row_tables_byte_difference', original_bytes-table_bytes),
        ('normalized_context_byte_count', len(raw)),
        ('bundle_to_context_byte_difference', source_bytes-len(raw)),
    ):
        matrix.integer(receipt[key], expected, expected)
    if predicates is None:
        require(receipt['original_predicate_row_count'] is None,
                'Omitted predicate catalog count must remain null')
    else:
        matrix.integer(receipt['original_predicate_row_count'], len(predicates), len(predicates))
    require(source_bytes >= original_bytes-len(canonical({'measurements': [], 'predicates': None})),
            'Asserted source bundle too small to contain expanded row tables')


def _checked(files, expected):
    """Return exact verified context and expanded rows with the integrity receipt."""
    require(type(files) is dict and set(files) == set(LIMITS)
            and all(type(raw) is bytes for raw in files.values()),
            'Exact fixed normalized context package bytes required')
    receipt = _receipt(files[normalized.RECEIPT], expected)
    handoff._bounded(files, LIMITS, receipt['maximum_package_bytes'])
    raw = files[normalized.CONTEXT]
    require(canonical(receipt['files']) == canonical(handoff._manifest({normalized.CONTEXT: raw})),
            'Exact normalized context manifest differs')
    value = _context(raw, receipt)
    rows, predicates = codec.expand(value['tables'])
    supplied, unavailable, catalog_count = _rows(value, rows, predicates)
    _account(receipt, raw, value['tables'], rows, predicates)
    result = {
        'format': FORMAT, 'normalized_context_receipt_sha256': expected,
        'normalized_context_sha256': value[normalized.PIN],
        'asserted_bundle_sha256': value['bundle_sha256'],
        'asserted_bundle_offline_integrity_sha256': value['bundle_offline_integrity_sha256'],
        'asserted_source_page_sha256s': value['source_page_sha256s'],
        'asserted_original_bundle_total_byte_count': receipt['original_bundle_total_byte_count'],
        'asserted_final_packet_sha256s': value['final_packet_sha256s'],
        'availability_filter': value['availability_filter'],
        'offset': value['offset'], 'returned_row_count': len(rows),
        'returned_supplied_row_count': supplied, 'returned_unavailable_row_count': unavailable,
        'target_measurement_scope_count': value['target_measurement_scope_count'],
        'complete_unfiltered_target_included': value['complete_unfiltered_target_included'],
        'supplied_predicate_definition_count': catalog_count,
        'original_canonical_row_tables_byte_count': receipt['original_canonical_row_tables_byte_count'],
        'normalized_canonical_tables_byte_count': receipt['normalized_canonical_tables_byte_count'],
        'row_tables_byte_difference': receipt['row_tables_byte_difference'],
        'normalized_context_byte_count': len(raw),
        'package_byte_count': sum(map(len, files.values())),
        'files': handoff._manifest(files),
        'exact_independently_pinned_context_package_checked': True,
        'normalized_tables_canonically_expanded_and_reencoded': True,
        'range_availability_numeric_and_provenance_consistency_checked': True,
        'expanded_row_byte_accounting_independently_reproduced': True,
        'underlying_bundle_observations_and_identities_remain_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private offline normalized integrity receipt exceeds byte budget')
    return value, rows, predicates, result


def verify_files(files, expected):
    return _checked(files, expected)[3]


@replay.unchanged_sources
def _material(root, expected, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local offline normalized context inspection required')
    root = single.clientop._root(Path(root), verify=True)
    single.operator._separate([root, *map(single.review._path, extras)])
    single.clientop.ws.exact_names(root, tuple(LIMITS))
    receipt_raw = single.storage._private_bytes(root/normalized.RECEIPT, normalized.MAX_RECEIPT_BYTES)
    receipt = _receipt(receipt_raw, expected)
    allowance = min(codec.MAX_CONTEXT_BYTES, receipt['maximum_package_bytes']-len(receipt_raw))
    require(allowance > 0, 'No remaining normalized context byte capacity')
    files = {normalized.RECEIPT: receipt_raw,
             normalized.CONTEXT: single.storage._private_bytes(root/normalized.CONTEXT, allowance)}
    value, rows, predicates, result = _checked(files, expected)

    def recheck():
        single.clientop.ws.exact_names(root, tuple(LIMITS))
        for name, raw in files.items():
            single.reviewop._repeat(root/name, raw, LIMITS[name])
        single.clientop.ws.exact_names(root, tuple(LIMITS))

    recheck()
    return value, rows, predicates, result, recheck


def preview(root, expected, *, confirmed=False, extras=()):
    return _material(root, expected, confirmed=confirmed, extras=extras)[3]


def retain(root, expected, *, target, verification_pin, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit local integrity receipt retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(root, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact normalized context inspection changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_RECEIPT_BYTES)
    single.reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-normalized-context', type=Path, required=True)
        p.add_argument('--normalized-context-receipt-sha256', required=True)
        p.add_argument('--confirm-local-gap-checkpoint-normalized-context-integrity',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_normalized_context, a.normalized_context_receipt_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private offline normalized context integrity refused; inspect exact receipt and files.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
