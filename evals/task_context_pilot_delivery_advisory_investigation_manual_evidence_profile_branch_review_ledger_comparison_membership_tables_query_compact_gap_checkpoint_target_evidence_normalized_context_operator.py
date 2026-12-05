"""Create a compact, lossless row context for an authorized external reviewer.

The original bundle remains the evidence artifact. This local operation
verifies the entire bundle and its separately retained offline integrity
receipt, then factors repeated population and packet metadata into tables.
Every measurement and optional predicate row must expand byte-for-byte
to the original canonical row representation. No provider is contacted,
no permission inferred, and no token saving is claimed from byte counts.
"""
from pathlib import Path

from . import checkpoint_evidence_context as codec
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_integrity_operator as integrity

bundle = integrity.bundle
evidence = integrity.evidence
single = integrity.single
matrix = integrity.matrix
canonical = integrity.canonical
digest = integrity.digest
require = integrity.require
verifier = integrity.verifier
handoff = integrity.handoff

FORMAT = bundle.FORMAT + '-normalized-context.v1'
PIN = 'checkpoint_target_evidence_normalized_context_sha256'
RECEIPT_FORMAT = FORMAT + '-receipt.v1'
RECEIPT_PIN = 'checkpoint_target_evidence_normalized_context_receipt_sha256'
CONTEXT = 'private-normalized-evidence-context.json'
RECEIPT = 'private-normalized-evidence-context-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = codec.MAX_CONTEXT_BYTES + MAX_RECEIPT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*integrity.FALSE_FIELDS,
    'source_bundle_modified',
    'measurements_summarized_or_rounded',
    'missing_rows_silently_removed',
    'token_savings_measured',
    'external_provider_contacted',
    'context_is_external_disclosure_permission',
)))


def _rows(files, value):
    rows = []
    for entry in value['pages']:
        page = verifier._json(files[entry['name']], value['maximum_page_bytes'])
        rows.extend(page['rows'])
    require(len(rows) == value['returned_row_count'], 'Exact original bundle rows required')
    catalog = (verifier._json(files[bundle.CATALOG], bundle.MAX_CATALOG_BYTES)
               if value['predicate_catalog_included'] else None)
    return rows, catalog


def _build(files, value, checked, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    rows, catalog = _rows(files, value)
    predicates = catalog['rows'] if catalog is not None else None
    tables = codec.pack(rows, predicates)
    expanded_rows, expanded_predicates = codec.expand(tables)
    require(canonical(expanded_rows) == canonical(rows)
            and canonical(expanded_predicates) == canonical(predicates),
            'Lossless normalized evidence row round trip differs')
    catalog_scope = None if catalog is None else {
        key: catalog[key] for key in (
            'original_query_count', 'supplied_selection_snapshot_ordinals',
            'missing_selection_snapshot_ordinals', 'target_predicate_definition_count',
            'supplied_target_predicate_definition_count', 'unavailable_target_predicate_definition_count',
        )}
    context = {
        'format': FORMAT,
        'bundle_sha256': value[bundle.PIN],
        'bundle_offline_integrity_sha256': checked[integrity.PIN],
        **{key: value[key] for key in (*integrity.IDENTITIES, *integrity.DENOMINATORS,
            'target', 'final_packet_sha256s', 'offset', 'returned_row_count', 'omitted_filtered_rows_before',
            'omitted_filtered_rows_after', 'omitted_by_availability_filter_count', 'next_offset',
            'complete_filtered_target_included', 'complete_unfiltered_target_included',
            'predicate_catalog_included', 'predicate_catalog_sha256')},
        'source_page_sha256s': [entry['page_sha256'] for entry in value['pages']],
        'catalog_scope': catalog_scope,
        'tables': tables,
        'readme': [
            'Read each table using its explicitly listed column names.',
            'Join population metadata by population_id and packet provenance by packet_ordinal.',
            'An unavailable measurement is null, never an observed zero.',
            'Do not sum overlapping populations or infer joint measurements from marginals.',
            'Packet order is retained order, not verified chronology.',
            'Source packet identities and observations are assertions of the pinned source bundle.',
            'Interpretation, source authorization and authoritative evidence replay remain separate.',
        ],
        'lossless_original_measurement_and_predicate_rows': True,
        'private_metadata_visible_in_context': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    context[PIN] = digest(context)
    raw = canonical(context)
    require(len(raw) <= codec.MAX_CONTEXT_BYTES, 'Normalized evidence context exceeds byte budget')
    # Compare like with like: the raw row tables and normalized tables,
    # and separately the complete original package and new JSON file.
    # Do not claim a token, price, latency or quality improvement.
    original_rows_bytes = len(canonical({'measurements': rows, 'predicates': predicates}))
    normalized_tables_bytes = len(canonical(tables))
    source_bytes = sum(map(len, files.values()))
    receipt = {
        'format': RECEIPT_FORMAT,
        'bundle_sha256': value[bundle.PIN],
        'bundle_offline_integrity_sha256': checked[integrity.PIN],
        'normalized_context_sha256': context[PIN],
        'normalized_context_bytes_sha256': digest(context),
        'original_measurement_row_count': len(rows),
        'original_predicate_row_count': None if predicates is None else len(predicates),
        'normalized_population_count': len(tables['populations']),
        'normalized_packet_count': len(tables['packets']),
        'original_canonical_row_tables_byte_count': original_rows_bytes,
        'normalized_canonical_tables_byte_count': normalized_tables_bytes,
        'row_tables_byte_difference': original_rows_bytes-normalized_tables_bytes,
        'original_bundle_total_byte_count': source_bytes,
        'normalized_context_byte_count': len(raw),
        'bundle_to_context_byte_difference': source_bytes-len(raw),
        'maximum_package_bytes': maximum,
        'files': handoff._manifest({CONTEXT: raw}),
        'canonical_row_round_trip_checked': True,
        'original_bundle_remains_separate_required_evidence': True,
        'byte_counts_are_not_token_cost_or_quality_measurements': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[RECEIPT_PIN] = digest(receipt)
    result = {CONTEXT: raw, RECEIPT: canonical(receipt)}
    limits = {CONTEXT: codec.MAX_CONTEXT_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
    handoff._bounded(result, limits, maximum)
    return result, limits, receipt


def project(files, expected, integrity_pin, maximum):
    require(matrix.pin(integrity_pin), 'Independent bundle integrity digest required')
    checked = integrity.verify_files(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact standalone bundle integrity digest differs')
    value, _ = integrity._receipt(files[bundle.RECEIPT], expected)
    result, _, receipt = _build(files, value, checked, maximum)
    return result, receipt


def _package(root, expected, integrity_pin, retained_integrity, maximum,
             *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(integrity_pin),
            'Explicit local normalized context and independent integrity pin required')
    retained_integrity = single.review._path(retained_integrity)
    files, value, checked, recheck = integrity._material(
        root, expected, confirmed=True, extras=[retained_integrity, *extras])
    require(checked[integrity.PIN] == integrity_pin,
            'Exact independently retained bundle integrity differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    result, limits, receipt = _build(files, value, checked, maximum)
    recheck()
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    return result, limits, receipt


def preview(*args, confirmed=False):
    return _package(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private normalized context retention and independent preview digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, limits, receipt = _package(*args, confirmed=True, extras=[root])
    require(receipt[RECEIPT_PIN] == expected, 'Original exact normalized context preview changed')
    handoff._write(root, files, limits, verify_existing)
    return receipt


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-target-evidence-bundle', type=Path, required=True)
        p.add_argument('--target-evidence-bundle-sha256', required=True)
        p.add_argument('--retained-bundle-integrity', type=Path, required=True)
        p.add_argument('--bundle-integrity-sha256', required=True)
        p.add_argument('--max-context-package-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-normalized-evidence-context',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_target_evidence_bundle, a.target_evidence_bundle_sha256,
                a.bundle_integrity_sha256, a.retained_bundle_integrity,
                a.max_context_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[RECEIPT_PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private normalized evidence context refused; inspect exact bundle, integrity and budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
