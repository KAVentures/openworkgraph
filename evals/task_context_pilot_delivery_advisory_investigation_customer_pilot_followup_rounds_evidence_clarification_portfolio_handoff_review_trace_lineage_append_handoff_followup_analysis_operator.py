"""Import a strictly parsed external AI evidence-plan proposal.

Reproduce the exact retained human-selected worklist, including its
response schema and incomplete worksheet. Preserve original raw model
bytes and their canonical representation separately. Validate item and
reference scope only; no source access, evidence request, provider call
or business action is performed.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_operator as followupop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as prepareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-followup-evidence-plan-import.v1'
PIN = 'advisory_customer_pilot_clarification_append_followup_evidence_plan_import_sha256'
RAW = 'private-raw-untrusted-followup-evidence-plan.json'
CANONICAL = 'private-canonical-untrusted-followup-evidence-plan.json'
VALIDATION = 'private-followup-evidence-plan-validation.json'
RECEIPT = 'private-followup-evidence-plan-import-receipt.json'
MAX_RAW_BYTES = prepareop.MAX_RAW_BYTES
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
LIMITS = {RAW: MAX_RAW_BYTES, CANONICAL: plan.MAX_RESPONSE_BYTES,
          VALIDATION: plan.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FALSE_FIELDS = tuple(field for field in plan.FALSE_FIELDS if field not in
                     ('model_text_included', 'claim_text_included'))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(worklist, expected, worklist_package_pin, schema_pin, worksheet_pin, raw, raw_pin, maximum):
    """Build private import artifacts from an independently reproduced worklist."""
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(worklist_package_pin) and matrix.pin(schema_pin) and matrix.pin(worksheet_pin)
            and digest(plan.schema(worklist, expected)) == schema_pin
            and digest(plan.blank(worklist, expected)) == worksheet_pin,
            'Exact retained worklist response schema and blank worksheet identities required')
    value, encoded, response_pin = prepareop.parse(raw, raw_pin)
    validation = plan.validate(worklist, expected, value, response_pin)
    files = {RAW: raw, CANONICAL: encoded, VALIDATION: canonical(validation)}
    receipt = {
        'format': FORMAT, 'original_worklist_package_sha256': worklist_package_pin,
        'followup_worklist_sha256': expected, 'response_schema_bytes_sha256': schema_pin,
        'blank_evidence_plan_bytes_sha256': worksheet_pin,
        'raw_untrusted_model_response_bytes_sha256': raw_pin,
        'canonical_untrusted_model_response_bytes_sha256': response_pin,
        'evidence_plan_validation_sha256': validation[plan.PIN],
        'raw_was_already_canonical': raw == encoded,
        'raw_byte_count': len(raw), 'canonical_byte_count': len(encoded),
        'original_reviewed_claim_occurrence_count': validation['original_reviewed_claim_occurrence_count'],
        'selected_followup_item_count': validation['selected_followup_item_count'],
        'omitted_reviewed_claim_occurrence_count': validation['omitted_reviewed_claim_occurrence_count'],
        'item_assessment_counts': validation['item_assessment_counts'],
        'proposed_request_count': validation['proposed_request_count'],
        'distinct_exact_request_count': validation['distinct_exact_request_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_raw_untrusted_model_text_retained_separately': True,
        'canonicalization_preserved_parsed_json_structure': True,
        'all_request_references_structurally_item_local': True,
        'separate_human_review_and_source_authorization_required': True,
        'original_response_repaired': False, **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt, validation


@replay.unchanged_sources
def _material(args, worklist_root, worklist_package_pin, raw_path, raw_pin, maximum, extras=(), *, include_originals=False):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(worklist_package_pin)
            and matrix.pin(raw_pin), 'Complete exact original worklist and raw model response required')
    root = clientop._root(Path(worklist_root), verify=True)
    raw_path = Path(raw_path)
    raw = storage._private_bytes(raw_path, MAX_RAW_BYTES)
    require(sha256(raw).hexdigest() == raw_pin, 'Original raw model response digest differs')
    original, receipt, worklist = followupop._package(*args, extras=[root, raw_path, *extras])
    require(receipt[followupop.PIN] == worklist_package_pin,
            'Original exact retained follow-up worklist changed')
    reconcileop._repeat(root, original, followupop.LIMITS)
    files, result, validation = project(
        worklist, worklist[followup.PIN], worklist_package_pin,
        receipt['response_schema_bytes_sha256'], receipt['blank_evidence_plan_bytes_sha256'],
        raw, raw_pin, maximum)
    require(storage._private_bytes(raw_path, MAX_RAW_BYTES) == raw,
            'Original raw untrusted model response changed during import')
    reconcileop._repeat(root, original, followupop.LIMITS)
    return (files, result, validation, worklist, json.loads(files[CANONICAL])) if include_originals else (files, result, validation)


def preview(args, worklist_root, worklist_package_pin, raw_path, raw_pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit private local untrusted evidence-plan import required')
    return _material(args, worklist_root, worklist_package_pin, raw_path, raw_pin, maximum)[1]


def retain(args, worklist_root, worklist_package_pin, raw_path, raw_pin, maximum, *,
           target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact evidence-plan import preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _material(args, worklist_root, worklist_package_pin, raw_path, raw_pin,
                                  maximum, [root])
    require(receipt[PIN] == expected, 'Original exact private evidence-plan import preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    followupop._binding_flags(p)
    p.add_argument('--followup-scope', type=Path, required=True)
    p.add_argument('--followup-scope-sha256', required=True)
    p.add_argument('--max-worklist-bytes', type=int, required=True)
    p.add_argument('--worklist-package', type=Path, required=True)
    p.add_argument('--worklist-package-sha256', required=True)
    p.add_argument('--raw-response', type=Path, required=True)
    p.add_argument('--raw-response-sha256', required=True)
    p.add_argument('--max-import-bytes', type=int, required=True)


def _binding_arguments(a):
    binding = followupop._binding_arguments(a)
    worklist = (*binding, a.followup_scope, a.followup_scope_sha256, a.max_worklist_bytes)
    return (worklist, a.worklist_package, a.worklist_package_sha256,
            a.raw_response, a.raw_response_sha256, a.max_import_bytes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _binding_flags(p)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--validation-sha256', required=True)
            p.add_argument('--family', choices=('items', 'requests', 'exact_repeated_request_groups'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _binding_arguments(a)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private evidence-plan validation page disclosure required')
            _, _, validation = _material(*args)
            result = plan.page(validation, a.validation_sha256, a.family, a.offset, a.limit)
            field = plan.PAGE_PIN
        else:
            result = (preview(*args, confirmed=True) if a.operation == 'preview'
                      else retain(*args, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private evidence-plan import refused; inspect exact worklist, raw response and item-local evidence aliases.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
