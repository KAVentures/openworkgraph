"""Audit an untrusted external citation attachment to existing claim occurrences.

The existing human analysis claim roster remains the claim identity
source. This operator checks a separately pinned original attachment
and exact compact evidence context. It neither reopens the original
claim text nor evaluates whether a cited row supports the claim.
"""
from pathlib import Path

from . import checkpoint_evidence_citation_attachment as attachment
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as claim_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator as integrity
from . import task_context_pilot_replay as replay

normalized = integrity.normalized
single = integrity.single
matrix = integrity.matrix
canonical = integrity.canonical
digest = integrity.digest
require = integrity.require

FORMAT = normalized.FORMAT + '-citation-attachment-audit.v1'
PIN = 'checkpoint_target_evidence_normalized_context_citation_attachment_audit_sha256'
MAX_BYTES = attachment.MAX_RESULT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*integrity.FALSE_FIELDS,
    *claim_review.FALSE_FIELDS,
    'original_claim_return_or_handoff_independently_replayed',
    'original_claim_text_embedded',
    'original_claim_text_semantically_evaluated',
    'citation_role_match_establishes_semantic_support',
    'attachment_author_identity_verified',
    'attachment_is_human_disposition',
    'attachment_is_external_disclosure_permission',
)))


def _roster_checked(roster, roster_pin):
    claim_review._check(roster, roster_pin, claim_review.ROSTER_PIN, claim_review.ROSTER)
    require(roster['private_claim_text_excluded'] is True
            and roster['exact_quote_presence_not_semantic_support'] is True,
            'Exact private nonauthorizing claim roster required')
    roster_rows = roster['rows']
    require(type(roster_rows) is list, 'Exact original claim roster rows required')
    matrix.integer(roster['original_claim_count'], len(roster_rows), len(roster_rows))
    require(matrix.pin(roster['branch_followup_analysis_return_sha256'])
            and matrix.pin(roster['normalized_response_bytes_sha256']),
            'Exact asserted original claim return identity required')
    return roster_rows


def _build(value, rows, predicates, checked, expected, roster, roster_pin, raw, raw_pin, maximum):
    roster_rows = _roster_checked(roster, roster_pin)
    audit = attachment.project(
        raw, raw_pin, roster_pin, value[normalized.PIN], roster_rows,
        rows, predicates, value['target_measurement_scope_count'],
        value['target']['target_query_ordinals'], maximum)
    result = {
        'format': FORMAT,
        'normalized_context_receipt_sha256': expected,
        'normalized_context_offline_integrity_sha256': checked[integrity.PIN],
        'asserted_bundle_sha256': value['bundle_sha256'],
        'asserted_checkpoint_sha256': value['checkpoint_sha256'],
        'asserted_original_claim_return_sha256': roster['branch_followup_analysis_return_sha256'],
        'asserted_normalized_claim_response_bytes_sha256': roster['normalized_response_bytes_sha256'],
        'target_measurement_scope_count': value['target_measurement_scope_count'],
        'target_query_ordinals': value['target']['target_query_ordinals'],
        'context_availability_filter': value['availability_filter'],
        'context_offset': value['offset'],
        'context_retained_row_count': value['returned_row_count'],
        'context_predicate_catalog_included': value['predicate_catalog_included'],
        'maximum_audit_bytes': maximum,
        **audit,
        'exact_context_offline_integrity_reproduced': True,
        'independently_pinned_claim_roster_metadata_checked': True,
        'independent_exact_original_attachment_bytes_checked': True,
        'all_attached_claim_occurrence_digests_matched': True,
        'all_returned_citation_row_digests_and_availability_roles_matched': True,
        'attachment_is_untrusted_external_data': True,
        'original_claim_return_identity_remains_assertion': True,
        'separate_human_semantic_review_required': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum, 'Exact citation attachment audit exceeds byte budget')
    return result


def project(files, expected, integrity_pin, roster, roster_pin, raw, raw_pin, maximum):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked = integrity._checked(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return _build(value, rows, predicates, checked, expected, roster, roster_pin, raw, raw_pin, maximum)


@replay.unchanged_sources
def _material(root, expected, integrity_pin, retained_integrity, roster_path, roster_pin, *,
              confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(integrity_pin),
            'Explicit local citation material inspection and independent integrity pin required')
    retained_integrity = single.review._path(retained_integrity)
    roster_path = single.review._path(roster_path)
    value, rows, predicates, checked, recheck = integrity._material(
        root, expected, confirmed=True, extras=[retained_integrity, roster_path, *extras])
    require(checked[integrity.PIN] == integrity_pin,
            'Exact independently retained context integrity differs')
    integrity_raw = canonical(checked)
    single.reviewop._repeat(retained_integrity, integrity_raw, integrity.MAX_RECEIPT_BYTES)
    roster_raw = single.storage._private_bytes(roster_path, claim_review.MAX_BYTES)
    roster = normalized.verifier._json(roster_raw, claim_review.MAX_BYTES)
    _roster_checked(roster, roster_pin)

    def verify_again():
        recheck()
        single.reviewop._repeat(retained_integrity, integrity_raw, integrity.MAX_RECEIPT_BYTES)
        single.reviewop._repeat(roster_path, roster_raw, claim_review.MAX_BYTES)

    verify_again()
    return value, rows, predicates, checked, roster, verify_again


def preview(root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
            attachment_path, attachment_pin, maximum, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local untrusted citation attachment audit required')
    attachment_path = single.review._path(attachment_path)
    value, rows, predicates, checked, roster, recheck = _material(
        root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
        confirmed=True, extras=[attachment_path, *extras])
    raw = single.storage._private_bytes(attachment_path, attachment.MAX_RAW_BYTES)
    result = _build(value, rows, predicates, checked, expected, roster, roster_pin, raw, attachment_pin, maximum)
    recheck()
    single.reviewop._repeat(attachment_path, raw, attachment.MAX_RAW_BYTES)
    return result

def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private citation attachment audit retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact citation attachment audit preview changed')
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
        p.add_argument('--retained-claim-roster', type=Path, required=True)
        p.add_argument('--claim-roster-sha256', required=True)
        p.add_argument('--citation-attachment', type=Path, required=True)
        p.add_argument('--citation-attachment-sha256', required=True)
        p.add_argument('--max-audit-bytes', type=int, required=True)
        p.add_argument('--confirm-local-untrusted-context-citation-attachment', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_normalized_context, a.normalized_context_receipt_sha256,
                a.context_integrity_sha256, a.retained_context_integrity,
                a.retained_claim_roster, a.claim_roster_sha256,
                a.citation_attachment, a.citation_attachment_sha256, a.max_audit_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private untrusted citation attachment refused; inspect exact context, roster, attachment and bounds.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
