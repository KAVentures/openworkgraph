"""Prepare and enforce a bounded citation workset, using existing private sources.

No model is contacted. The selected metadata is not claim text, evidence
values, or disclosure permission. A constrained audit independently
reproduces the workset before checking the original returned bytes.
"""
from pathlib import Path

from . import checkpoint_evidence_citation_workset as workset
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_attachment_operator as audit

integrity = audit.integrity
normalized = audit.normalized
single = audit.single
matrix = audit.matrix
canonical = audit.canonical
digest = audit.digest
require = audit.require

PIN = 'checkpoint_target_evidence_citation_workset_sha256'
AUDIT_PIN = 'checkpoint_target_evidence_citation_workset_audit_sha256'
AUDIT_FORMAT = workset.FORMAT + '-constrained-audit.v1'


def _build(value, rows, predicates, checked, expected, roster, roster_pin,
           selected_claims, selected_references, maximum):
    roster_rows = audit._roster_checked(roster, roster_pin)
    body = workset.prepare(
        roster_pin, value[normalized.PIN], roster_rows, rows, predicates,
        value['target_measurement_scope_count'], value['target']['target_query_ordinals'],
        selected_claims, selected_references, maximum)
    result = {
        **body,
        'normalized_context_receipt_sha256': expected,
        'normalized_context_offline_integrity_sha256': checked[integrity.PIN],
        'asserted_original_claim_return_sha256': roster['branch_followup_analysis_return_sha256'],
        'asserted_normalized_claim_response_bytes_sha256': roster['normalized_response_bytes_sha256'],
        'maximum_workset_bytes': maximum,
        'exact_context_offline_integrity_reproduced': True,
        'independently_pinned_claim_roster_metadata_checked': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(audit.FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum, 'Exact citation workset exceeds explicit byte budget')
    return result


def project(files, expected, integrity_pin, roster, roster_pin,
            selected_claims, selected_references, maximum):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked = integrity._checked(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return _build(value, rows, predicates, checked, expected, roster, roster_pin,
                  selected_claims, selected_references, maximum)


def _reproduce(value, rows, predicates, checked, expected, roster, roster_pin,
               retained, retained_pin):
    require(type(retained) is dict and matrix.pin(retained_pin)
            and retained.get(PIN) == retained_pin,
            'Independent exact citation workset digest required')
    require(type(retained.get('claims')) is list
            and 1 <= len(retained['claims']) <= audit.attachment.MAX_CLAIMS
            and type(retained.get('citations')) is list
            and 1 <= len(retained['citations']) <= workset.refs.MAX_REFERENCES,
            'Bounded original citation workset selection required')
    claims = [row['claim_reference'] for row in retained['claims']]
    references = []
    for row in retained['citations']:
        matched = row['independent_row_digest_matched']
        require(matched is None or matched is True, 'Exact selected reference pin state required')
        references.append((row['kind'], row['ordinal'], row['row_sha256'] if matched is True else None))
    rebuilt = _build(value, rows, predicates, checked, expected, roster, roster_pin,
                     claims, references, retained['maximum_workset_bytes'])
    require(rebuilt[PIN] == retained_pin and canonical(rebuilt) == canonical(retained),
            'Exact citation workset does not reproduce from current pinned sources')
    return rebuilt


def _audit(value, rows, predicates, checked, expected, roster, roster_pin,
           retained, retained_pin, raw, raw_pin, maximum):
    rebuilt = _reproduce(value, rows, predicates, checked, expected, roster, roster_pin,
                         retained, retained_pin)
    checked_attachment = audit._build(value, rows, predicates, checked, expected, roster,
                                      roster_pin, raw, raw_pin, maximum)
    body = dict(checked_attachment)
    original_audit_pin = body.pop(audit.PIN)
    result = {
        **body,
        'format': AUDIT_FORMAT,
        'unconstrained_citation_attachment_audit_sha256': original_audit_pin,
        'citation_workset_sha256': retained_pin,
        'exact_workset_reproduced': True,
        **workset.constrain(checked_attachment, rebuilt),
    }
    # Keep the original attachment audit digest as a separate asserted
    # sub-result identity, not as the digest of this extended object.
    result[AUDIT_PIN] = digest(result)
    require(len(canonical(result)) <= maximum, 'Exact constrained citation audit exceeds byte budget')
    return result


def project_audit(files, expected, integrity_pin, roster, roster_pin,
                  retained, retained_pin, raw, raw_pin, maximum):
    require(matrix.pin(integrity_pin), 'Independent normalized context integrity digest required')
    value, rows, predicates, checked = integrity._checked(files, expected)
    require(checked[integrity.PIN] == integrity_pin,
            'Exact normalized context integrity digest differs')
    return _audit(value, rows, predicates, checked, expected, roster, roster_pin,
                  retained, retained_pin, raw, raw_pin, maximum)


def preview(root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
            selected_claims, selected_references, maximum, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local citation workset preparation required')
    value, rows, predicates, checked, roster, recheck = audit._material(
        root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
        confirmed=True, extras=extras)
    result = _build(value, rows, predicates, checked, expected, roster, roster_pin,
                    selected_claims, selected_references, maximum)
    recheck()
    return result


def preview_audit(root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
                  workset_path, workset_pin, attachment_path, attachment_pin, maximum,
                  *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local constrained untrusted citation audit required')
    workset_path = single.review._path(workset_path)
    attachment_path = single.review._path(attachment_path)
    value, rows, predicates, checked, roster, recheck = audit._material(
        root, expected, integrity_pin, retained_integrity, roster_path, roster_pin,
        confirmed=True, extras=[workset_path, attachment_path, *extras])
    workset_raw = single.storage._private_bytes(workset_path, workset.MAX_BYTES)
    retained = normalized.verifier._json(workset_raw, workset.MAX_BYTES)
    raw = single.storage._private_bytes(attachment_path, audit.attachment.MAX_RAW_BYTES)
    result = _audit(value, rows, predicates, checked, expected, roster, roster_pin,
                    retained, workset_pin, raw, attachment_pin, maximum)
    recheck()
    single.reviewop._repeat(workset_path, workset_raw, workset.MAX_BYTES)
    single.reviewop._repeat(attachment_path, raw, audit.attachment.MAX_RAW_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False, constrained_audit=False):
    require(confirmed is True and matrix.pin(expected) and type(constrained_audit) is bool,
            'Explicit private citation result retention and independent preview digest required')
    target = single.review._path(target)
    fn, key, maximum = ((preview_audit, AUDIT_PIN, audit.MAX_BYTES) if constrained_audit
                        else (preview, PIN, workset.MAX_BYTES))
    result = fn(*args, confirmed=True, extras=[target])
    require(result[key] == expected, 'Original exact citation result preview changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, maximum)
    single.reviewop._repeat(target, raw, maximum)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify', 'audit-preview', 'audit-export', 'audit-verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        constrained = operation.startswith('audit-')
        p.add_argument('--retained-normalized-context', type=Path, required=True)
        p.add_argument('--normalized-context-receipt-sha256', required=True)
        p.add_argument('--retained-context-integrity', type=Path, required=True)
        p.add_argument('--context-integrity-sha256', required=True)
        p.add_argument('--retained-claim-roster', type=Path, required=True)
        p.add_argument('--claim-roster-sha256', required=True)
        if constrained:
            p.add_argument('--retained-citation-workset', type=Path, required=True)
            p.add_argument('--citation-workset-sha256', required=True)
            p.add_argument('--citation-attachment', type=Path, required=True)
            p.add_argument('--citation-attachment-sha256', required=True)
            p.add_argument('--max-audit-bytes', type=int, required=True)
            p.add_argument('--confirm-local-untrusted-context-citation-attachment',
                           action='store_true', required=True)
        else:
            p.add_argument('--claim', action='append', required=True)
            p.add_argument('--reference', action='append', nargs=3,
                           metavar=('KIND', 'ORDINAL', 'DIGEST_OR_LOOKUP'), required=True)
            p.add_argument('--max-workset-bytes', type=int, required=True)
            p.add_argument('--confirm-local-gap-checkpoint-citation-workset',
                           action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if not operation.endswith('preview'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_normalized_context, a.normalized_context_receipt_sha256,
                a.context_integrity_sha256, a.retained_context_integrity,
                a.retained_claim_roster, a.claim_roster_sha256)
        constrained = a.operation.startswith('audit-')
        if constrained:
            args += (a.retained_citation_workset, a.citation_workset_sha256,
                     a.citation_attachment, a.citation_attachment_sha256, a.max_audit_bytes)
        else:
            refs = [(kind, int(ordinal), None if pin == 'lookup' else pin)
                    for kind, ordinal, pin in a.reference]
            args += (a.claim, refs, a.max_workset_bytes)
        if a.operation.endswith('preview'):
            result = (preview_audit if constrained else preview)(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256, confirmed=True,
                            verify_existing=a.operation.endswith('verify'), constrained_audit=constrained)
        print(canonical(result).decode('ascii') if a.show_private_json
              else result[AUDIT_PIN if constrained else PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private citation workset or constrained audit refused; inspect exact inputs and bounds.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
