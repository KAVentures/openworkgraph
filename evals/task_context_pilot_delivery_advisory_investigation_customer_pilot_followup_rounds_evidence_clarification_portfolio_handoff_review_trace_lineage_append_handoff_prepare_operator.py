"""Prepare strict JSON returned by an external AI for canonical local import.

Raw UTF-8 bytes and the original handoff are independently pinned.
Whitespace and JSON representation may be canonicalized, but no
claim, reference, assessment, flag or structure is repaired, inferred
or removed. Reject duplicate keys, nonfinite constants, surrounding
prose and Markdown fences. Original bytes remain unchanged and private.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-preparation.v1'
PIN = 'advisory_customer_pilot_clarification_append_analysis_preparation_sha256'
CANONICAL = 'private-canonical-model-response.json'
VALIDATION = 'private-model-response-preparation-validation.json'
RECEIPT = 'private-model-response-preparation-receipt.json'
MAX_RAW_BYTES = 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
LIMITS = {CANONICAL: analysis.MAX_RESPONSE_BYTES, VALIDATION: analysis.MAX_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
FALSE_FIELDS = (*analysis.FALSE_FIELDS, 'raw_original_modified',
                'invalid_response_repaired', 'model_claims_added_or_removed',
                'markdown_fences_stripped', 'untrusted_model_text_forwarded')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON object key in untrusted model response')
        result[key] = value
    return result


def _constant(value):
    raise ValueError('Nonfinite constant in untrusted model response')


def parse(raw, expected):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_RAW_BYTES
            and matrix.pin(expected) and sha256(raw).hexdigest() == expected,
            'Independent exact bounded raw model response digest required')
    # A raw model response is one strict UTF-8 JSON object. No parsing
    # fallback may drop prose, Markdown fences, duplicated keys or fields.
    text = raw.decode('utf-8', errors='strict')
    require(not text.startswith('\ufeff'), 'Unexpected UTF-8 BOM in untrusted model response')
    value = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    require(isinstance(value, dict), 'Exactly one JSON object is required')
    encoded = canonical(value)
    require(0 < len(encoded) <= analysis.MAX_RESPONSE_BYTES,
            'Canonical untrusted model response exceeds byte budget')
    # A strict canonical round trip must preserve the parsed object.
    require(json.loads(encoded, object_pairs_hook=_pairs, parse_constant=_constant) == value,
            'Canonical representation changed parsed model response structure')
    return value, encoded, sha256(encoded).hexdigest()


def project(context, context_pin, handoff_package_pin, raw, expected, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(handoff_package_pin), 'Independent exact original retained handoff package digest required')
    value, encoded, response_pin = parse(raw, expected)
    validation = analysis.validate(context, context_pin, value, response_pin)
    files = {CANONICAL: encoded, VALIDATION: canonical(validation)}
    receipt = {
        'format': FORMAT, 'original_handoff_package_sha256': handoff_package_pin,
        'handoff_sha256': context_pin, 'raw_model_response_bytes_sha256': expected,
        'canonical_model_response_bytes_sha256': response_pin,
        'analysis_validation_sha256': validation[analysis.PIN],
        'raw_byte_count': len(raw), 'canonical_byte_count': len(encoded),
        'raw_was_already_canonical': raw == encoded,
        'scoped_prepared_job_count': validation['scoped_prepared_job_count'],
        'omitted_prepared_job_count': validation['omitted_prepared_job_count'],
        'job_assessment_counts': validation['job_assessment_counts'],
        'total_claim_count': validation['total_claim_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_raw_bytes_independently_pinned': True,
        'canonicalization_preserved_parsed_json_structure': True,
        'all_claim_references_structurally_in_scope': True,
        'human_review_required_before_use': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt


@replay.unchanged_sources
def _material(args, handoff_root, handoff_package_pin, raw_path, raw_pin, maximum, extras=()):
    require(len(args) == 7 and matrix.pin(handoff_package_pin) and matrix.pin(raw_pin),
            'Exact original scope, handoff and raw response bindings required')
    handoff_root = clientop._root(Path(handoff_root), verify=True)
    raw_path = Path(raw_path)
    operator._separate([Path(args[1]), Path(args[4]), handoff_root, raw_path, *map(Path, extras)])
    raw = storage._private_bytes(raw_path, MAX_RAW_BYTES)
    original, original_receipt, context = handoffop._package(
        *args, extras=[handoff_root, raw_path, *extras])
    require(original_receipt[handoffop.PIN] == handoff_package_pin,
            'Original exact retained handoff package changed')
    reconcileop._repeat(handoff_root, original, handoffop.LIMITS)
    files, receipt = project(context, context[handoff.PIN], handoff_package_pin, raw, raw_pin, maximum)
    require(storage._private_bytes(raw_path, MAX_RAW_BYTES) == raw,
            'Original raw untrusted model response changed during preparation')
    reconcileop._repeat(handoff_root, original, handoffop.LIMITS)
    # Reproduce the original retained handoff after parsing model output.
    second, second_receipt, _ = handoffop._package(*args, extras=[handoff_root, raw_path, *extras])
    require(second == original and second_receipt == original_receipt,
            'Original source package or scope changed during response preparation')
    require(storage._private_bytes(raw_path, MAX_RAW_BYTES) == raw,
            'Original raw untrusted model response changed during preparation')
    return files, receipt


def preview(args, handoff_root, handoff_package_pin, raw_path, raw_pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit local untrusted model response preparation required')
    return _material(args, handoff_root, handoff_package_pin, raw_path, raw_pin, maximum)[1]


def retain(args, handoff_root, handoff_package_pin, raw_path, raw_pin, maximum, *,
           target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact model response preparation preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, handoff_root, handoff_package_pin, raw_path, raw_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact model response preparation preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--kind', choices=handoff.KINDS, required=True)
        p.add_argument('--append-package', type=Path, required=True)
        p.add_argument('--append-package-sha256', required=True)
        p.add_argument('--max-inspection-bytes', type=int, required=True)
        p.add_argument('--scope', type=Path, required=True)
        p.add_argument('--scope-sha256', required=True)
        p.add_argument('--max-handoff-bytes', type=int, required=True)
        p.add_argument('--handoff-package', type=Path, required=True)
        p.add_argument('--handoff-package-sha256', required=True)
        p.add_argument('--raw-response', type=Path, required=True)
        p.add_argument('--raw-response-sha256', required=True)
        p.add_argument('--max-preparation-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes)
        args = (original, a.handoff_package, a.handoff_package_sha256,
                a.raw_response, a.raw_response_sha256, a.max_preparation_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private model response preparation refused; supply one strict JSON object with exact original bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
