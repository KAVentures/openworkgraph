"""Import exact untrusted independent evaluation proposals, without executing them."""
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator as prepareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_operator as evaluationop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation as evaluation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_reviewed_claim_evaluation_response as response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-reviewed-claim-evaluation-import.v1'
PIN = 'advisory_reviewed_claim_evaluation_import_sha256'
RAW = 'private-raw-untrusted-evaluation-proposal.json'
CANONICAL = 'private-canonical-untrusted-evaluation-proposal.json'
VALIDATION = 'private-evaluation-proposal-validation.json'
RECEIPT = 'private-evaluation-proposal-import-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
LIMITS = {RAW: prepareop.MAX_RAW_BYTES, CANONICAL: response.MAX_RESPONSE_BYTES,
          VALIDATION: response.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(value, expected, evaluation_package_pin, schema_pin, blank_pin, raw, raw_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(evaluation_package_pin) and matrix.pin(schema_pin) and matrix.pin(blank_pin)
            and digest(response.schema(value, expected)) == schema_pin
            and digest(response.blank(value, expected)) == blank_pin,
            'Exact retained evaluation schema and blank worksheet required')
    parsed, encoded, response_pin = prepareop.parse(raw, raw_pin)
    validation = response.validate(value, expected, parsed, response_pin)
    files = {RAW: raw, CANONICAL: encoded, VALIDATION: canonical(validation)}
    receipt = {
        'format': FORMAT, 'original_evaluation_package_sha256': evaluation_package_pin,
        'evaluation_context_sha256': expected, 'response_schema_bytes_sha256': schema_pin,
        'blank_response_bytes_sha256': blank_pin, 'raw_evaluation_response_bytes_sha256': raw_pin,
        'canonical_evaluation_response_bytes_sha256': response_pin,
        'evaluation_validation_sha256': validation[response.PIN],
        'raw_byte_count': len(raw), 'canonical_byte_count': len(encoded),
        'raw_was_already_canonical': raw == encoded,
        'selected_claim_occurrence_count': validation['selected_claim_occurrence_count'],
        'omitted_eligible_claim_occurrence_count': validation['omitted_eligible_claim_occurrence_count'],
        'assessment_counts': validation['assessment_counts'],
        'untrusted_item_occurrence_count': validation['untrusted_item_occurrence_count'],
        'distinct_exact_item_count': validation['distinct_exact_item_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_raw_untrusted_response_retained_separately': True,
        'original_response_repaired': False, 'canonicalization_preserved_parsed_json_structure': True,
        'all_proposals_remain_untrusted': True, 'separate_human_review_required_before_use': True,
        **dict.fromkeys(response.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt, validation


@replay.unchanged_sources
def _material(args, evaluation_root, evaluation_pin, raw_path, raw_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(evaluation_pin)
            and matrix.pin(raw_pin), 'Complete exact retained evaluation handoff and raw response required')
    root = clientop._root(Path(evaluation_root), verify=True)
    raw_path = Path(profile._path(str(raw_path)))
    ws.private_dir(raw_path.parent)
    raw = storage._private_bytes(raw_path, prepareop.MAX_RAW_BYTES)
    require(sha256(raw).hexdigest() == raw_pin, 'Original raw evaluation response digest differs')
    original, receipt, value = evaluationop._package(*args, extras=[root, raw_path, *extras])
    require(receipt[evaluationop.PIN] == evaluation_pin, 'Original exact retained evaluation handoff changed')
    reconcileop._repeat(root, original, evaluationop.LIMITS)
    files, result, validation = project(value, value[evaluation.PIN], evaluation_pin,
                                        receipt['response_schema_bytes_sha256'],
                                        receipt['blank_response_bytes_sha256'],
                                        raw, raw_pin, maximum)
    require(storage._private_bytes(raw_path, prepareop.MAX_RAW_BYTES) == raw,
            'Original raw evaluation response changed during import')
    reconcileop._repeat(root, original, evaluationop.LIMITS)
    return files, result, validation


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local evaluation response import required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact evaluation response preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _material(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private evaluation import changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    evaluationop._package_flags(p)
    p.add_argument('--retained-evaluation-package', type=Path, required=True)
    p.add_argument('--retained-evaluation-package-sha256', required=True)
    p.add_argument('--raw-evaluation-response', type=Path, required=True)
    p.add_argument('--raw-evaluation-response-sha256', required=True)
    p.add_argument('--max-evaluation-import-bytes', type=int, required=True)


def _binding_arguments(a):
    return (evaluationop._package_arguments(a), a.retained_evaluation_package,
            a.retained_evaluation_package_sha256, a.raw_evaluation_response,
            a.raw_evaluation_response_sha256, a.max_evaluation_import_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _binding_flags(p)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--validation-sha256', required=True)
            p.add_argument('--family', choices=('claims', 'items', 'exact_repeated_item_groups'), required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _binding_arguments(a)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private text-free evaluation validation page disclosure required')
            _, _, validation = _material(*args)
            result = response.page(validation, a.validation_sha256, a.family, a.offset, a.limit)
            field = result[response.PAGE_PIN]
        else:
            result = (preview(*args, confirmed=True) if a.operation == 'preview'
                      else retain(*args, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private evaluation import refused; inspect exact retained evaluation and proposal bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
