"""Retain an explicit bounded range of independently verified checkpoint evidence.

Pages preserve their existing canonical format and independently pinned
identities. The optional target predicate catalog includes only definitions
actually present in the retained packets, not guessed predicates or source
text. The package is private. No AI, provider, or external transfer is
performed; neither the receipt nor the catalog is authorization.
"""
from pathlib import Path

from . import checkpoint_evidence_page_ranges as ranges
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_operator as evidence

structural = evidence.structural
checkpoint = evidence.checkpoint
single = evidence.single
matrix = evidence.matrix
canonical = evidence.canonical
digest = evidence.digest
require = evidence.require
verifier = evidence.verifier
coverage = evidence.coverage
gap = evidence.gap
handoff = checkpoint.handoff

FORMAT = checkpoint.FORMAT + '-target-evidence-bundle.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_sha256'
CATALOG_FORMAT = FORMAT + '-predicate-catalog.v1'
CATALOG_PIN = 'checkpoint_target_evidence_predicate_catalog_sha256'
RECEIPT = 'private-target-evidence-bundle-receipt.json'
CATALOG = 'private-target-evidence-predicates.json'
MAX_PAGES = 32
MAX_CATALOG_BYTES = 128 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_PAGES * evidence.MAX_PAGE_BYTES + MAX_CATALOG_BYTES + MAX_RECEIPT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((
    *(field for field in evidence.FALSE_FIELDS if field != 'predicate_definitions_embedded'),
    'external_provider_contacted',
    'automatic_external_distribution_performed',
    'missing_predicate_definition_inferred',
    'row_order_is_review_priority',
    'bundle_is_authoritative_original_source_replay',
    'atomic_multi_file_write_guaranteed',
)))


def page_name(ordinal):
    matrix.integer(ordinal, 1, MAX_PAGES)
    return 'private-target-evidence-page-%03d.json' % ordinal


def limits(page_count, include_catalog, page_maximum):
    matrix.integer(page_count, 1, MAX_PAGES)
    matrix.integer(page_maximum, 1, evidence.MAX_PAGE_BYTES)
    require(type(include_catalog) is bool, 'Explicit predicate catalog inclusion flag required')
    result = {page_name(i): page_maximum for i in range(1, page_count+1)}
    if include_catalog:
        result[CATALOG] = MAX_CATALOG_BYTES
    result[RECEIPT] = MAX_RECEIPT_BYTES
    return result


def _catalog(inputs):
    value, checked, cover, _, packets = inputs
    ordinals = value['target']['target_query_ordinals']
    by_ordinal = {row['query_ordinal']: row for row in cover['predicates']}
    rows = []
    for ordinal in ordinals:
        original = by_ordinal[ordinal]
        suppliers = [packet for packet in packets if ordinal in packet['predicates']]
        require(original['supplying_packet_ordinals'] ==
                [packet['ordinal'] for packet in suppliers]
                and original['predicate_supplied'] is bool(suppliers),
                'Exact observed predicate suppliers required')
        predicate = original['predicate']
        require((predicate is not None) is bool(suppliers)
                and all(canonical(packet['predicates'][ordinal]) == canonical(predicate)
                        for packet in suppliers),
                'Exact retained predicate definition required')
        rows.append({
            'query_ordinal': ordinal,
            'status': 'supplied' if suppliers else 'unavailable',
            'predicate': predicate,
            'supplying_packet_count': len(suppliers),
            'supplying_packets': evidence._provenance(
                value, [packet['ordinal'] for packet in suppliers]),
        })
    result = {
        'format': CATALOG_FORMAT,
        'checkpoint_sha256': value[checkpoint.PIN],
        'checkpoint_structural_verification_sha256': checked[structural.PIN],
        'full_query_sha256': value['full_query_sha256'],
        'final_coverage_sha256': cover[coverage.PIN],
        'target_query_ordinals': ordinals,
        'original_query_count': cover['original_query_count'],
        'supplied_selection_snapshot_ordinals': cover['supplied_selection_snapshot_ordinals'],
        'missing_selection_snapshot_ordinals': cover['missing_selection_snapshot_ordinals'],
        'target_predicate_definition_count': len(rows),
        'supplied_target_predicate_definition_count': sum(row['status'] == 'supplied' for row in rows),
        'unavailable_target_predicate_definition_count': sum(row['status'] != 'supplied' for row in rows),
        'rows': rows,
        'predicate_definitions_are_structural_membership_constraints': True,
        'missing_predicate_definitions_are_null': True,
        'private_metadata_visible_in_catalog': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[CATALOG_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_CATALOG_BYTES,
            'Exact private predicate catalog exceeds byte budget')
    return result


def _build(inputs, availability, offset, count, page_size, include_catalog,
           page_maximum, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    matrix.integer(page_maximum, 1, evidence.MAX_PAGE_BYTES)
    require(type(include_catalog) is bool, 'Explicit predicate catalog inclusion flag required')
    value, checked, cover, plan, _ = inputs
    index = evidence._filtered_index(inputs, availability)
    rows, _, supplied, filtered = index
    unavailable = len(rows)-supplied
    total = ranges.filtered_total(availability, supplied, unavailable)
    require(total == len(filtered), 'Exact filtered row denominator required')
    planned = ranges.plan(total, offset, count, page_size, MAX_PAGES)
    files = {}
    page_rows = []
    last = 0
    size = 0
    for ordinal, interval in enumerate(planned, 1):
        start, limit, returned = interval
        page = evidence._page_indexed(inputs, availability, index, start, limit, page_maximum)
        last = ranges.check_page(page, interval, total, availability, supplied, unavailable, last)
        raw = canonical(page)
        name = page_name(ordinal)
        size += len(raw)
        require(size < maximum, 'No remaining bundle receipt byte capacity')
        files[name] = raw
        page_rows.append({
            'page_ordinal': ordinal, 'name': name, 'page_sha256': page[evidence.PIN],
            'offset': start, 'limit': limit, 'returned_row_count': returned,
            'first_target_scope_ordinal': page['rows'][0]['target_scope_ordinal'] if returned else None,
            'last_target_scope_ordinal': last if returned else None,
            'byte_count': len(raw),
        })
    catalog_pin = None
    if include_catalog:
        catalog = _catalog(inputs)
        raw = canonical(catalog)
        size += len(raw)
        require(size < maximum, 'No remaining bundle receipt byte capacity')
        files[CATALOG] = raw
        catalog_pin = catalog[CATALOG_PIN]
    end = offset+count
    receipt = {
        'format': FORMAT,
        'checkpoint_sha256': value[checkpoint.PIN],
        'checkpoint_structural_verification_sha256': checked[structural.PIN],
        'full_query_sha256': value['full_query_sha256'],
        'final_coverage_sha256': cover[coverage.PIN],
        'final_gap_requests_sha256': plan[gap.PIN],
        'final_packet_sha256s': value['final_packet_sha256s'],
        'target': value['target'],
        'target_population_count': plan['target_population_count'],
        'target_query_count': plan['target_query_count'],
        'target_measurement_scope_count': len(rows),
        'target_supplied_measurement_scope_count': supplied,
        'target_unavailable_measurement_scope_count': unavailable,
        'remaining_packet_capacity': value['remaining_packet_capacity'],
        'availability_filter': availability,
        'filtered_row_count': total,
        'offset': offset, 'requested_row_count': count,
        'returned_row_count': sum(row['returned_row_count'] for row in page_rows),
        'omitted_filtered_rows_before': offset,
        'omitted_filtered_rows_after': total-end,
        'omitted_by_availability_filter_count': len(rows)-total,
        'next_offset': end if end < total else None,
        'complete_filtered_target_included': offset == 0 and end == total,
        'complete_unfiltered_target_included': availability == 'all' and offset == 0 and end == total,
        'page_size': page_size, 'page_count': len(page_rows), 'pages': page_rows,
        'predicate_catalog_included': include_catalog,
        'predicate_catalog_sha256': catalog_pin,
        'maximum_page_bytes': page_maximum,
        'maximum_package_bytes': maximum,
        'payload_byte_count_excluding_receipt': size,
        'files': handoff._manifest(files),
        'exact_checkpoint_independently_structurally_verified': True,
        'pages_use_one_reconciled_target_availability_index': True,
        'all_requested_rows_preserved_without_truncation': True,
        'page_order_is_original_target_order_not_chronology': True,
        'private_metadata_visible_in_bundle': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    file_limits = limits(len(page_rows), include_catalog, page_maximum)
    handoff._bounded(files, file_limits, maximum)
    return files, file_limits, receipt


def project(files, expected, structural_pin, availability, offset, count, page_size,
            include_catalog, page_maximum, maximum):
    """Pure package projection, retaining exact existing page format."""
    inputs = evidence._inputs(files, expected, structural_pin)
    result, _, receipt = _build(inputs, availability, offset, count, page_size,
                                include_catalog, page_maximum, maximum)
    return result, receipt


def _package(root, expected, structural_pin, retained_structural, availability,
             offset, count, page_size, include_catalog, page_maximum, maximum,
             *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(structural_pin),
            'Explicit local private evidence bundle and independent structural verification required')
    retained_structural = single.review._path(retained_structural)
    files, _, checked, recheck = structural._material(
        root, expected, confirmed=True, extras=[retained_structural, *extras])
    require(checked[structural.PIN] == structural_pin,
            'Exact independently retained structural verification differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_structural, raw, structural.MAX_RECEIPT_BYTES)
    inputs = evidence._inputs_from_verified(files, expected, checked)
    result, file_limits, receipt = _build(
        inputs, availability, offset, count, page_size, include_catalog, page_maximum, maximum)
    recheck()
    single.reviewop._repeat(retained_structural, raw, structural.MAX_RECEIPT_BYTES)
    return result, file_limits, receipt


def preview(*args, confirmed=False):
    return _package(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit bundle retention and independent preview digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, file_limits, receipt = _package(*args, confirmed=True, extras=[root])
    require(receipt[PIN] == expected, 'Original exact target evidence bundle preview changed')
    handoff._write(root, files, file_limits, verify_existing)
    return receipt


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-gap-checkpoint', type=Path, required=True)
        p.add_argument('--gap-checkpoint-sha256', required=True)
        p.add_argument('--retained-checkpoint-verification', type=Path, required=True)
        p.add_argument('--checkpoint-verification-sha256', required=True)
        p.add_argument('--availability', choices=evidence.AVAILABILITY, required=True)
        p.add_argument('--offset', type=int, required=True)
        p.add_argument('--row-count', type=int, required=True)
        p.add_argument('--page-size', type=int, required=True)
        p.add_argument('--include-predicate-catalog', action='store_true')
        p.add_argument('--max-page-bytes', type=int, required=True)
        p.add_argument('--max-bundle-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-target-evidence-bundle',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_gap_checkpoint, a.gap_checkpoint_sha256,
                a.checkpoint_verification_sha256, a.retained_checkpoint_verification,
                a.availability, a.offset, a.row_count, a.page_size, a.include_predicate_catalog,
                a.max_page_bytes, a.max_bundle_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private target evidence bundle refused; inspect exact checkpoint, range and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
