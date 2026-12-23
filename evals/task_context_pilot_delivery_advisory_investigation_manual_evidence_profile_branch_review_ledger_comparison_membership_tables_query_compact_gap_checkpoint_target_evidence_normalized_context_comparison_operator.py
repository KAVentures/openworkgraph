"""Compare exact disclosed evidence across two pinned normalized contexts.

Same-checkpoint comparison or an explicitly asserted forward packet
prefix relation is required. The result is a descriptive local index
of retained row digests and availability, not evidence that omitted
rows were deleted, revoked, or unavailable. No provider is contacted.
"""
from pathlib import Path

from . import checkpoint_evidence_context_comparison as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator as integrity
from . import task_context_pilot_replay as replay

normalized = integrity.normalized
single = integrity.single
matrix = integrity.matrix
canonical = integrity.canonical
digest = integrity.digest
require = integrity.require

FORMAT = normalized.FORMAT + '-disclosed-context-comparison.v1'
PIN = 'checkpoint_target_evidence_normalized_context_comparison_sha256'
MAX_BYTES = comparison.MAX_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*integrity.FALSE_FIELDS,
    'checkpoint_append_history_independently_replayed',
    'left_only_row_assumed_deleted_or_revoked',
    'right_only_row_assumed_newly_observed',
    'outside_context_row_assumed_unavailable',
    'disclosure_delta_is_source_truth_change',
    'review_conclusion_generated',
    'external_provider_contacted',
)))



def _cross_marginals(left_rows, right_rows):
    """Reuse exact bundle arithmetic to reconcile shared query marginals."""
    known = {}
    for row in [*left_rows, *right_rows]:
        if row['status'] != 'supplied':
            continue
        marginals = integrity.integrity._numeric(
            row, row['population_retained_distinct_byte_count'],
            row['population_original_membership_group_count'])
        for ordinal, matched in marginals.items():
            key = row['population_id'], ordinal
            require(key not in known or known[key] == matched,
                    'Common asserted query marginals differ across context disclosures')
            known[key] = matched


def _cross(left, right, relation):
    a, a_rows, a_predicates, _ = left
    b, b_rows, b_predicates, _ = right
    known = {}
    for rows in (a_rows, b_rows, a_predicates or [], b_predicates or []):
        comparison._known_packet_metadata(dict(enumerate(rows)), known)
    integrity.partial_lineage.check_packet_lineage(
        len(b['final_packet_sha256s']), known, b['target']['maximum_request_count'])
    _cross_marginals(a_rows, b_rows)
    if relation == 'same_checkpoint':
        # Reconcile the union of missing rows only for one exact
        # checkpoint. A later appended checkpoint can legitimately
        # have a different remaining roster and ordinal assignments.
        missing = {row['target_scope_ordinal']: row for row in [*a_rows, *b_rows]
                   if row['status'] != 'supplied'}
        populations, scopes = integrity.integrity._target(a)
        integrity.partial_lineage.check_missing_requests(
            list(missing.values()), populations, scopes, a['target']['max_populations_per_request'],
            a['target']['maximum_request_count'],
            complete=len(missing) == a['target_unavailable_measurement_scope_count'])


def _build(left, right, relation, kind, filter_name, offset, limit, maximum):
    a, a_rows, a_predicates, a_checked = left
    b, b_rows, b_predicates, b_checked = right
    page = comparison.project(a, a_rows, a_predicates, b, b_rows, b_predicates,
                              relation, kind, filter_name, offset, limit, maximum)
    # Check the other retained category even when it is not being
    # paged, so hiding a contradiction behind a filter cannot pass.
    other = 'predicate' if kind == 'measurement' else 'measurement'
    comparison.project(a, a_rows, a_predicates, b, b_rows, b_predicates,
                       relation, other, 'all', 0, 1, MAX_BYTES)
    _cross(left, right, relation)
    result = {
        'format': FORMAT,
        'left_context_sha256': a[normalized.PIN],
        'right_context_sha256': b[normalized.PIN],
        'left_context_receipt_sha256': a_checked['normalized_context_receipt_sha256'],
        'right_context_receipt_sha256': b_checked['normalized_context_receipt_sha256'],
        'left_context_offline_integrity_sha256': a_checked[integrity.PIN],
        'right_context_offline_integrity_sha256': b_checked[integrity.PIN],
        'asserted_left_checkpoint_sha256': a['checkpoint_sha256'],
        'asserted_right_checkpoint_sha256': b['checkpoint_sha256'],
        'asserted_original_full_query_sha256': a['full_query_sha256'],
        'target': a['target'],
        'left_context_availability_filter': a['availability_filter'],
        'right_context_availability_filter': b['availability_filter'],
        'left_context_offset': a['offset'],
        'right_context_offset': b['offset'],
        'left_context_complete_unfiltered_target_included': a['complete_unfiltered_target_included'],
        'right_context_complete_unfiltered_target_included': b['complete_unfiltered_target_included'],
        'maximum_comparison_bytes': maximum,
        **page,
        'both_exact_contexts_offline_integrity_reproduced': True,
        'all_common_disclosed_rows_of_requested_kind_checked_before_paging': True,
        'both_retained_reference_categories_reconciled': True,
        'combined_disclosed_population_packet_and_marginal_consistency_checked': True,
        'same_checkpoint_combined_missing_roster_checked_when_applicable': True,
        'same_original_target_contract_checked': True,
        'omitted_context_distinct_from_unavailable_retained_observation': True,
        'asserted_packet_roster_relation_not_authoritative_history': True,
        'private_metadata_visible_in_comparison': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum, 'Exact context comparison receipt exceeds byte budget')
    return result


def _checked(files, expected, integrity_pin):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    result = integrity._checked(files, expected)
    require(result[3][integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return result


def project(left_files, left_expected, left_integrity_pin,
            right_files, right_expected, right_integrity_pin,
            relation, kind, filter_name, offset, limit, maximum):
    left = _checked(left_files, left_expected, left_integrity_pin)
    right = _checked(right_files, right_expected, right_integrity_pin)
    return _build(left, right, relation, kind, filter_name, offset, limit, maximum)


@replay.unchanged_sources
def _material(binding, extras):
    root, expected, integrity_pin, retained = binding
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked, recheck = integrity._material(
        root, expected, confirmed=True, extras=[retained, *extras])
    require(checked[integrity.PIN] == integrity_pin,
            'Exact independently retained context integrity differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained, raw, integrity.MAX_RECEIPT_BYTES)

    def verify_again():
        recheck()
        single.reviewop._repeat(retained, raw, integrity.MAX_RECEIPT_BYTES)

    return (value, rows, predicates, checked), verify_again


def preview(left_root, left_expected, left_integrity_pin, left_retained,
            right_root, right_expected, right_integrity_pin, right_retained,
            relation, kind, filter_name, offset, limit, maximum, *,
            confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local context comparison confirmation required')
    left_root = single.clientop._root(Path(left_root), verify=True)
    right_root = single.clientop._root(Path(right_root), verify=True)
    left_retained = single.review._path(left_retained)
    right_retained = single.review._path(right_retained)
    extras = list(map(single.review._path, extras))
    single.operator._separate([left_root, right_root, left_retained, right_retained, *extras])
    left, recheck_left = _material((left_root, left_expected, left_integrity_pin, left_retained),
                                   [right_root, right_retained, *extras])
    right, recheck_right = _material((right_root, right_expected, right_integrity_pin, right_retained),
                                     [left_root, left_retained, *extras])
    result = _build(left, right, relation, kind, filter_name, offset, limit, maximum)
    recheck_left()
    recheck_right()
    single.operator._separate([left_root, right_root, left_retained, right_retained, *extras])
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private comparison retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact context comparison preview changed')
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
        for side in ('left', 'right'):
            p.add_argument('--'+side+'-context', type=Path, required=True)
            p.add_argument('--'+side+'-context-receipt-sha256', required=True)
            p.add_argument('--'+side+'-context-integrity-sha256', required=True)
            p.add_argument('--'+side+'-retained-context-integrity', type=Path, required=True)
        p.add_argument('--relation', choices=comparison.RELATIONS, required=True)
        p.add_argument('--kind', choices=comparison.refs.KINDS, required=True)
        p.add_argument('--filter', choices=comparison.FILTERS, required=True)
        p.add_argument('--offset', type=int, required=True)
        p.add_argument('--limit', type=int, required=True)
        p.add_argument('--max-comparison-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-context-comparison', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.left_context, a.left_context_receipt_sha256, a.left_context_integrity_sha256,
                a.left_retained_context_integrity,
                a.right_context, a.right_context_receipt_sha256, a.right_context_integrity_sha256,
                a.right_retained_context_integrity,
                a.relation, a.kind, a.filter, a.offset, a.limit, a.max_comparison_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private context comparison refused; inspect exact contexts, relation and bounds.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
