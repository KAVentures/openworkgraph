"""Import one exact raw untrusted external returned-evidence analysis.

The original question package and all originating evidence are
independently reproduced. Raw and canonical responses remain separate
from the text-free validation report. Matching quotes are byte checks,
not validation of inference, source truth or business authorization.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as prepareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis as analysis
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-returned-evidence-analysis-import.v1'
PIN = 'advisory_returned_evidence_analysis_import_sha256'
RAW = 'private-raw-untrusted-returned-evidence-analysis.json'
CANONICAL = 'private-canonical-untrusted-returned-evidence-analysis.json'
VALIDATION = 'private-returned-evidence-analysis-validation.json'
RECEIPT = 'private-returned-evidence-analysis-import-receipt.json'
MAX_RAW_BYTES = prepareop.MAX_RAW_BYTES
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
LIMITS = {RAW: MAX_RAW_BYTES, CANONICAL: analysis.MAX_RESPONSE_BYTES,
          VALIDATION: analysis.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(value, expected, question_package_pin, schema_pin, blank_pin, raw, raw_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(question_package_pin) and matrix.pin(schema_pin) and matrix.pin(blank_pin)
            and digest(analysis.schema(value, expected)) == schema_pin
            and digest(analysis.blank(value, expected)) == blank_pin,
            'Exact retained question response schema and blank worksheet identities required')
    response, encoded, response_pin = prepareop.parse(raw, raw_pin)
    validation = analysis.validate(value, expected, response, response_pin)
    files = {RAW: raw, CANONICAL: encoded, VALIDATION: canonical(validation)}
    receipt = {
        'format': FORMAT, 'original_question_package_sha256': question_package_pin,
        'question_context_sha256': expected, 'response_schema_bytes_sha256': schema_pin,
        'blank_response_bytes_sha256': blank_pin, 'raw_model_response_bytes_sha256': raw_pin,
        'canonical_model_response_bytes_sha256': response_pin,
        'returned_analysis_validation_sha256': validation[analysis.PIN],
        'raw_byte_count': len(raw), 'canonical_byte_count': len(encoded),
        'raw_was_already_canonical': raw == encoded,
        'selected_human_question_count': validation['selected_human_question_count'],
        'handoff_collection_items_without_question_count': validation['handoff_collection_items_without_question_count'],
        'question_assessment_counts': validation['question_assessment_counts'],
        'untrusted_claim_count': validation['untrusted_claim_count'],
        'exact_quote_occurrence_count': validation['exact_quote_occurrence_count'],
        'exact_quote_byte_membership_count': validation['exact_quote_byte_membership_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_raw_untrusted_model_text_retained_separately': True,
        'summary_contains_no_model_or_quote_text': True, 'original_response_repaired': False,
        'canonicalization_preserved_parsed_json_structure': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(analysis.FALSE_FIELDS, False),
    }
    # The source question package does not receive model responses.
    # This local importer does retain one supplied raw response, not an
    # actual provider-authenticated transport response.
    receipt.pop('external_ai_response_received', None)
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt, validation


def _material(args, question_root, question_pin, raw_path, raw_pin, maximum, extras=(), *, include_originals=False):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(question_pin)
            and matrix.pin(raw_pin), 'Complete exact original question and raw model response required')
    root = clientop._root(Path(question_root), verify=True)
    raw_path = Path(raw_path)
    raw = storage._private_bytes(raw_path, MAX_RAW_BYTES)
    require(sha256(raw).hexdigest() == raw_pin, 'Original raw model response digest differs')
    original, receipt, value = questionop._package(*args, extras=[root, raw_path, *extras])
    require(receipt[questionop.PIN] == question_pin, 'Original exact retained question package changed')
    reconcileop._repeat(root, original, questionop.LIMITS)
    files, result, validation = project(value, value[questions.PIN], question_pin,
                                        receipt['response_schema_bytes_sha256'], receipt['blank_response_bytes_sha256'],
                                        raw, raw_pin, maximum)
    require(storage._private_bytes(raw_path, MAX_RAW_BYTES) == raw,
            'Original raw model response changed during import')
    reconcileop._repeat(root, original, questionop.LIMITS)
    if include_originals:
        return files, result, validation, value, json.loads(files[CANONICAL])
    return files, result, validation


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local returned analysis import required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact returned analysis import preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _material(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private returned analysis import changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    questionop._package_flags(p)
    p.add_argument('--question-package', type=Path, required=True)
    p.add_argument('--question-package-sha256', required=True)
    p.add_argument('--raw-analysis-response', type=Path, required=True)
    p.add_argument('--raw-analysis-response-sha256', required=True)
    p.add_argument('--max-analysis-import-bytes', type=int, required=True)


def _binding_arguments(a):
    return (questionop._package_arguments(a), a.question_package, a.question_package_sha256,
            a.raw_analysis_response, a.raw_analysis_response_sha256, a.max_analysis_import_bytes)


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
            p.add_argument('--family', choices=('questions', 'claims', 'exact_repeated_claim_groups'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _binding_arguments(a)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private returned analysis validation page required')
            _, _, validation = _material(*args)
            result = analysis.page(validation, a.validation_sha256, a.family, a.offset, a.limit)
            field = result[analysis.PAGE_PIN]
        else:
            result = (preview(*args, confirmed=True) if a.operation == 'preview'
                      else retain(*args, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private returned analysis import refused; inspect exact question bindings and quote bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
