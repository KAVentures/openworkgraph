"""Resolve exact references against an independently pinned normalized context.

An external reviewer can cite the normalized context identity, original
target scope ordinal or target predicate ordinal, and an independently
recorded exact row digest. A local operator can resolve or check only
those explicitly requested references. Missing context rows are not
unavailable observations, and a resolved reference does not validate
the reviewer's semantic claim or authorize an action.
"""
from pathlib import Path

from . import checkpoint_evidence_references as references
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator as integrity

normalized = integrity.normalized
single = integrity.single
matrix = integrity.matrix
canonical = integrity.canonical
digest = integrity.digest
require = integrity.require

FORMAT = normalized.FORMAT + '-exact-references.v1'
PIN = 'checkpoint_target_evidence_normalized_context_references_sha256'
MAX_BYTES = references.MAX_RESULT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*integrity.FALSE_FIELDS,
    'reference_presence_establishes_semantic_claim_truth',
    'row_digest_is_original_packet_digest',
    'missing_context_row_assumed_unavailable',
    'omitted_reference_automatically_retrieved',
    'external_review_approved',
    'external_action_authorized',
)))


def _build(value, rows, predicates, checked, expected, requested, maximum):
    matrix.integer(maximum, 1, MAX_BYTES)
    result_rows = references.resolve(
        rows, predicates, value['target_measurement_scope_count'],
        value['target']['target_query_ordinals'], requested, maximum)
    resolved = [row for row in result_rows if row['reference_state'] == 'resolved_retained_row']
    pinned = [row for row in resolved if row['independent_row_digest_matched'] is True]
    result = {
        'format': FORMAT,
        'normalized_context_receipt_sha256': expected,
        'normalized_context_sha256': value[normalized.PIN],
        'normalized_context_offline_integrity_sha256': checked[integrity.PIN],
        'asserted_bundle_sha256': value['bundle_sha256'],
        'asserted_checkpoint_sha256': value['checkpoint_sha256'],
        'asserted_full_query_sha256': value['full_query_sha256'],
        'target_measurement_scope_count': value['target_measurement_scope_count'],
        'target_query_ordinals': value['target']['target_query_ordinals'],
        'context_availability_filter': value['availability_filter'],
        'context_offset': value['offset'],
        'context_retained_row_count': value['returned_row_count'],
        'context_complete_unfiltered_target_included': value['complete_unfiltered_target_included'],
        'context_predicate_catalog_included': value['predicate_catalog_included'],
        'requested_reference_count': len(result_rows),
        'resolved_reference_count': len(resolved),
        'outside_context_reference_count': len(result_rows)-len(resolved),
        'independently_expected_row_digest_matched_count': len(pinned),
        'resolved_supplied_reference_count': sum(row['evidence_status'] == 'supplied' for row in resolved),
        'resolved_unavailable_reference_count': sum(row['evidence_status'] != 'supplied' for row in resolved),
        'maximum_result_bytes': maximum,
        'references': result_rows,
        'exact_context_offline_integrity_reproduced': True,
        'requested_reference_order_preserved': True,
        'resolved_rows_preserve_exact_canonical_values_and_provenance': True,
        'row_digests_are_sha256_of_exact_canonical_expanded_rows': True,
        'omitted_context_distinct_from_unavailable_retained_observation': True,
        'underlying_bundle_observations_and_identities_remain_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum,
            'Exact private evidence reference report exceeds explicit byte budget')
    return result


def project(files, expected, integrity_pin, requested, maximum):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked = integrity._checked(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return _build(value, rows, predicates, checked, expected, requested, maximum)


def preview(root, expected, integrity_pin, retained_integrity, requested, maximum,
            *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(integrity_pin),
            'Explicit local evidence reference confirmation and independent context integrity pin required')
    retained_integrity = single.review._path(retained_integrity)
    value, rows, predicates, checked, recheck = integrity._material(
        root, expected, confirmed=True, extras=[retained_integrity, *extras])
    require(checked[integrity.PIN] == integrity_pin,
            'Exact independently retained context integrity differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    result = _build(value, rows, predicates, checked, expected, requested, maximum)
    recheck()
    single.reviewop._repeat(retained_integrity, raw, integrity.MAX_RECEIPT_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private evidence reference retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact reference preview changed')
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
        p.add_argument('--reference', action='append', nargs=3, required=True,
                       metavar=('KIND', 'ORDINAL', 'SHA256_OR_LOOKUP'))
        p.add_argument('--max-reference-result-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-context-references', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        requested = [(kind, int(ordinal), None if pin == 'lookup' else pin)
                     for kind, ordinal, pin in a.reference]
        args = (a.retained_normalized_context, a.normalized_context_receipt_sha256,
                a.context_integrity_sha256, a.retained_context_integrity,
                requested, a.max_reference_result_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private context reference resolution refused; inspect exact context, reference scope and digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
