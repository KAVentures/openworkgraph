"""Create precomputed exact citation digest pages for a private context.

This index is descriptive metadata for an authorized human or external
AI reviewer. It does not expose measurement values, create new evidence,
or independently authenticate the asserted source bundle. All context
and separate integrity receipt bytes must reproduce before use.
"""
from pathlib import Path

from . import checkpoint_evidence_citation_index as index
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator as integrity

normalized = integrity.normalized
single = integrity.single
matrix = integrity.matrix
canonical = integrity.canonical
digest = integrity.digest
require = integrity.require

FORMAT = normalized.FORMAT + '-citation-index.v1'
PIN = 'checkpoint_target_evidence_normalized_context_citation_index_sha256'
MAX_BYTES = index.MAX_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*integrity.FALSE_FIELDS,
    'measurement_values_embedded_in_citation_index',
    'predicate_definitions_embedded_in_citation_index',
    'citation_digest_is_original_source_digest',
    'omitted_reference_automatically_retrieved',
    'citation_is_semantic_claim_verification',
    'citation_is_external_disclosure_permission',
)))


def _build(value, rows, predicates, checked, expected, kind, availability, offset, limit, maximum):
    page = index.project(rows, predicates, value['target_measurement_scope_count'],
                         value['target']['target_query_ordinals'], kind, availability,
                         offset, limit, maximum)
    result = {
        'format': FORMAT,
        'normalized_context_receipt_sha256': expected,
        'normalized_context_sha256': value[normalized.PIN],
        'normalized_context_offline_integrity_sha256': checked[integrity.PIN],
        'asserted_bundle_sha256': value['bundle_sha256'],
        'asserted_checkpoint_sha256': value['checkpoint_sha256'],
        'context_availability_filter': value['availability_filter'],
        'context_offset': value['offset'],
        'context_complete_unfiltered_target_included': value['complete_unfiltered_target_included'],
        'maximum_index_bytes': maximum,
        **page,
        'all_indexed_digests_computed_from_exact_canonical_expanded_rows': True,
        'context_offline_integrity_reproduced': True,
        'private_metadata_visible_in_index': True,
        'outside_context_references_not_indexed_as_unavailable': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum, 'Exact citation index receipt exceeds explicit byte budget')
    return result


def project(files, expected, integrity_pin, kind, availability, offset, limit, maximum):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked = integrity._checked(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return _build(value, rows, predicates, checked, expected, kind, availability, offset, limit, maximum)


def preview(root, expected, integrity_pin, retained_integrity, kind, availability, offset, limit,
            maximum, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(integrity_pin),
            'Explicit local citation index confirmation and independent context integrity pin required')
    retained_integrity = single.review._path(retained_integrity)
    value, rows, predicates, checked, recheck = integrity._material(
        root, expected, confirmed=True, extras=[retained_integrity, *extras])
    require(checked[integrity.PIN] == integrity_pin,
            'Exact independently retained context integrity differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    result = _build(value, rows, predicates, checked, expected, kind, availability, offset, limit, maximum)
    recheck()
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private citation index retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact citation index preview changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_BYTES)
    single.reviewop._repeat(target, raw, MAX_BYTES)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-normalized-context', type=Path, required=True)
        p.add_argument('--normalized-context-receipt-sha256', required=True)
        p.add_argument('--retained-context-integrity', type=Path, required=True)
        p.add_argument('--context-integrity-sha256', required=True)
        p.add_argument('--kind', choices=index.refs.KINDS, required=True)
        p.add_argument('--availability', choices=index.FILTERS, required=True)
        p.add_argument('--offset', type=int, required=True)
        p.add_argument('--limit', type=int, required=True)
        p.add_argument('--max-index-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-context-citation-index', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_normalized_context, a.normalized_context_receipt_sha256,
                a.context_integrity_sha256, a.retained_context_integrity,
                a.kind, a.availability, a.offset, a.limit, a.max_index_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private context citation index refused; inspect exact context, scope and budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
