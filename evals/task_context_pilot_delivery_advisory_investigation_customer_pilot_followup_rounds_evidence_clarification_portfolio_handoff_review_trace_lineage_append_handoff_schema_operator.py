"""Export an independently reproduced local structured external-AI request.

A portable request is not a provider API payload. The original retained
handoff is reproduced byte-for-byte; the output is a standard scoped
JSON Schema, portable request and exact serialized byte profile.
No provider is contacted and no original files are changed.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema as schema
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-structured-request-package.v1'
PIN = 'advisory_customer_pilot_clarification_append_structured_request_package_sha256'
SCHEMA = 'private-structured-response-schema.json'
REQUEST = 'private-portable-ai-request.json'
PROFILE = 'private-structured-request-byte-profile.json'
RECEIPT = 'private-structured-request-receipt.json'
MAX_PROFILE_BYTES = 16 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
LIMITS = {SCHEMA: schema.MAX_SCHEMA_BYTES, REQUEST: schema.MAX_REQUEST_BYTES,
          PROFILE: MAX_PROFILE_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(context, context_pin, handoff_package_pin, instructions, mode, input_maximum, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    response_schema = schema.schema(context, context_pin)
    schema_pin = digest(response_schema)
    portable = schema.request(context, context_pin, handoff_package_pin, response_schema, schema_pin,
                              instructions, mode, input_maximum)
    profile = schema.byte_profile(context, response_schema, portable, instructions)
    files = {SCHEMA: canonical(response_schema), REQUEST: canonical(portable), PROFILE: canonical(profile)}
    receipt = {
        'format': FORMAT, 'original_handoff_package_sha256': handoff_package_pin,
        'handoff_sha256': context_pin, 'response_schema_bytes_sha256': schema_pin,
        'portable_request_sha256': portable[schema.PIN], 'request_mode': mode,
        'analysis_task': context['analysis_task'],
        'scoped_prepared_job_count': profile['scoped_prepared_job_count'],
        'omitted_prepared_job_count': profile['omitted_prepared_job_count'],
        'exact_portable_request_bytes': profile['portable_request_bytes'],
        'exact_separate_schema_bytes': profile['response_schema_bytes'],
        'maximum_portable_request_bytes': input_maximum,
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_handoff_reproduced_by_source_bound_operator': True,
        'schema_is_standard_draft_2020_12': True, 'local_validation_remains_mandatory': True,
        'exact_serialized_bytes_not_token_estimate': True, **dict.fromkeys(schema.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt


@replay.unchanged_sources
def _material(args, handoff_root, handoff_package_pin, mode, input_maximum, maximum, extras=()):
    require(len(args) == 7 and matrix.pin(handoff_package_pin),
            'Exact complete original retained handoff bindings required')
    root = clientop._root(Path(handoff_root), verify=True)
    protected = [root, *map(Path, extras)]
    operator._separate([Path(args[1]), Path(args[4]), *protected])
    original, receipt, context = handoffop._package(*args, extras=protected)
    require(receipt[handoffop.PIN] == handoff_package_pin,
            'Original retained external AI handoff changed')
    reconcileop._repeat(root, original, handoffop.LIMITS)
    files, result = project(context, context[handoff.PIN], handoff_package_pin,
                             original[handoffop.INSTRUCTIONS], mode, input_maximum, maximum)
    reconcileop._repeat(root, original, handoffop.LIMITS)
    second, second_receipt, _ = handoffop._package(*args, extras=protected)
    require(second == original and second_receipt == receipt,
            'Original source package or scope changed during structured request export')
    reconcileop._repeat(root, original, handoffop.LIMITS)
    return files, result


def preview(args, handoff_root, handoff_package_pin, mode, input_maximum, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit local structured request preview required')
    return _material(args, handoff_root, handoff_package_pin, mode, input_maximum, maximum)[1]


def retain(args, handoff_root, handoff_package_pin, mode, input_maximum, maximum, *,
           target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact structured request preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _material(args, handoff_root, handoff_package_pin, mode, input_maximum, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact structured request preview changed')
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
        p.add_argument('--mode', choices=schema.MODES, required=True)
        p.add_argument('--max-portable-request-bytes', type=int, required=True)
        p.add_argument('--max-package-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes)
        args = (original, a.handoff_package, a.handoff_package_sha256, a.mode,
                a.max_portable_request_bytes, a.max_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private structured request refused; inspect exact original handoff and byte budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
