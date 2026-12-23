"""Local comparison of independently retained analyses of one exact handoff.

Reproduce the original append and scoped handoff once per boundary,
then independently reconstruct every retained response package using the
same canonical import builder as the individual operator. Compare only
structural features, never the truth or quality of the model's claims.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator as historyop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-comparison-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-comparison-package.v1'
PIN = 'advisory_customer_pilot_clarification_append_analysis_comparison_package_sha256'
REPORT = 'private-model-response-comparison.json'
RECEIPT = 'private-model-response-comparison-receipt.json'
MAX_INDEX_BYTES = 64 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
MAX_ANALYSIS_INPUT_BYTES = 32 * 1024 * 1024
FIELDS = ('response_ordinal', 'response_path', 'response_bytes_sha256', 'analysis_package_path',
          'analysis_package_sha256', 'maximum_analysis_bytes')
LIMITS = {REPORT: compare.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def specification(handoff_pin, entries):
    require(matrix.pin(handoff_pin) and isinstance(entries, (list, tuple))
            and 2 <= len(entries) <= compare.MAX_RESPONSES,
            'Explicit same-handoff bounded retained response roster required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == len(FIELDS) - 1,
                'Exact response path/digest, retained import path/digest and maximum required')
        row = dict(zip(FIELDS, (ordinal, *entry)))
        for key in ('response_path', 'analysis_package_path'):
            if isinstance(row[key], Path):
                row[key] = str(row[key])
        rows.append(row)
    result = {'format': SPEC, 'handoff_package_sha256': handoff_pin, 'responses': rows}
    validate_specification(result, digest(result))
    return result


def validate_specification(value, expected):
    matrix.exact(value, ('format', 'handoff_package_sha256', 'responses'))
    require(matrix.pin(expected) and digest(value) == expected
            and value['format'] == SPEC and matrix.pin(value['handoff_package_sha256'])
            and len(canonical(value)) <= MAX_INDEX_BYTES
            and isinstance(value['responses'], list)
            and 2 <= len(value['responses']) <= compare.MAX_RESPONSES,
            'Independent exact bounded response comparison index required')
    responses, receipts, paths, parsed = set(), set(), [], []
    for ordinal, row in enumerate(value['responses'], 1):
        matrix.exact(row, FIELDS)
        require(matrix.integer(row['response_ordinal'], 1, compare.MAX_RESPONSES) == ordinal
                and matrix.pin(row['response_bytes_sha256']) and row['response_bytes_sha256'] not in responses
                and matrix.pin(row['analysis_package_sha256']) and row['analysis_package_sha256'] not in receipts,
                'Distinct exact responses and retained import receipts in explicit order required')
        responses.add(row['response_bytes_sha256'])
        receipts.add(row['analysis_package_sha256'])
        response = historyop._path(row['response_path'])
        root = historyop._path(row['analysis_package_path'])
        maximum = matrix.integer(row['maximum_analysis_bytes'], 1, handoffop.MAX_IMPORT_BYTES)
        paths.extend((response, root))
        parsed.append((response, row['response_bytes_sha256'], root, row['analysis_package_sha256'], maximum))
    operator._separate(paths)
    return parsed, paths


def _repeat(original_root, original_files, retained, index_path, index_raw):
    for response, raw, root, files in retained:
        reviewop._repeat(response, raw, analysis.MAX_RESPONSE_BYTES)
        reconcileop._repeat(root, files, handoffop.IMPORT_LIMITS)
    reconcileop._repeat(original_root, original_files, handoffop.LIMITS)
    reviewop._repeat(index_path, index_raw, MAX_INDEX_BYTES)


@replay.unchanged_sources
def _material(args, handoff_root, handoff_pin, index_path, index_pin, input_maximum, extras=(), *, include_originals=False):
    require(len(args) == 7 and matrix.pin(handoff_pin), 'Complete original retained handoff bindings required')
    matrix.integer(input_maximum, 1, MAX_ANALYSIS_INPUT_BYTES)
    original_root = clientop._root(Path(handoff_root), verify=True)
    index_path = Path(index_path)
    index_raw, index = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    parsed, paths = validate_specification(index, index_pin)
    require(index['handoff_package_sha256'] == handoff_pin, 'Response comparison index binds different handoff')
    protected = [original_root, index_path, *paths, *map(Path, extras)]
    operator._separate([Path(args[1]), Path(args[4]), *protected])
    original_files, original_receipt, context = handoffop._package(*args, extras=protected)
    require(original_receipt[handoffop.PIN] == handoff_pin,
            'Original retained handoff package changed')
    reconcileop._repeat(original_root, original_files, handoffop.LIMITS)
    retained, entries, total = [], [], 0
    kind, _, package_pin, _, _, scope_pin, _ = args
    for response_path, response_pin, root, receipt_pin, maximum in parsed:
        root = clientop._root(root, verify=True)
        response_raw, response = reviewop._read(response_path, response_pin, analysis.MAX_RESPONSE_BYTES)
        files, receipt = handoffop._analysis_files(kind, package_pin, scope_pin, handoff_pin, context,
                                                   response_raw, response, response_pin, maximum)
        require(receipt[handoffop.IMPORT_PIN] == receipt_pin,
                'Independently retained analysis package differs from exact reproduction')
        total += len(response_raw) + sum(map(len, files.values()))
        require(total <= input_maximum, 'Combined distinct retained analysis inputs exceed byte budget')
        reconcileop._repeat(root, files, handoffop.IMPORT_LIMITS)
        validated = json.loads(files[handoffop.VALIDATION])
        entries.append((response, response_pin, validated, validated[analysis.PIN], receipt_pin))
        retained.append((response_path, response_raw, root, files))
    report = compare.project(context, context[handoff.PIN], handoff_pin, entries)
    _repeat(original_root, original_files, retained, index_path, index_raw)
    second, second_receipt, _ = handoffop._package(*args, extras=protected)
    require(second == original_files and second_receipt == original_receipt,
            'Original source package or scope changed during response comparison')
    _repeat(original_root, original_files, retained, index_path, index_raw)
    return (report, total, context, entries) if include_originals else (report, total)


def preview(args, handoff_root, handoff_pin, index_path, index_pin, input_maximum, *,
            confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local external AI response comparison required')
    return _material(args, handoff_root, handoff_pin, index_path, index_pin, input_maximum,
                     [target] if target is not None else [])[0]


def _package(args, handoff_root, handoff_pin, index_path, index_pin, input_maximum, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    report, total = _material(args, handoff_root, handoff_pin, index_path, index_pin, input_maximum, extras)
    return _package_from_report(report, total, handoff_pin, index_pin, input_maximum, maximum)


def _package_from_report(report, total, handoff_pin, index_pin, input_maximum, maximum):
    """Preserve the exact comparison package format for verified source-bound callers."""
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    matrix.integer(input_maximum, 1, MAX_ANALYSIS_INPUT_BYTES)
    matrix.integer(total, 1, input_maximum)
    require(matrix.pin(handoff_pin) and matrix.pin(index_pin)
            and report['original_handoff_package_sha256'] == handoff_pin,
            'Exact comparison package input bindings required')
    files = {REPORT: canonical(report)}
    receipt = {
        'format': FORMAT, 'original_handoff_package_sha256': handoff_pin,
        'response_comparison_index_bytes_sha256': index_pin, 'handoff_sha256': report['handoff_sha256'],
        'response_comparison_sha256': report[compare.PIN], 'response_count': report['response_count'],
        'scoped_prepared_job_count': report['scoped_prepared_job_count'],
        'omitted_prepared_job_count': report['omitted_prepared_job_count'],
        'total_claim_occurrence_count': report['total_claim_occurrence_count'],
        'distinct_exact_claim_count': report['distinct_exact_claim_count'],
        'job_assessment_relation_counts': report['job_assessment_relation_counts'],
        'maximum_analysis_input_bytes': input_maximum, 'reproduced_analysis_input_byte_count': total,
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_handoff_reproduced': True, 'all_individual_analysis_packages_reproduced': True,
        'no_model_output_text_copied_to_comparison': True,
        'sequential_reads_are_not_atomic_source_snapshot': True, **dict.fromkeys(compare.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private comparison package preview required')
    return _package(*args)[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison package preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private response comparison preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify', 'page'):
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
        p.add_argument('--comparison-index', type=Path, required=True)
        p.add_argument('--comparison-index-sha256', required=True)
        p.add_argument('--max-analysis-input-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'page':
            p.add_argument('--max-package-bytes', type=int, required=True)
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--comparison-sha256', required=True)
            p.add_argument('--family', required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes)
        args = (original, a.handoff_package, a.handoff_package_sha256, a.comparison_index,
                a.comparison_index_sha256, a.max_analysis_input_bytes)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private comparison page disclosure required')
            report = preview(*args, confirmed=True)
            result = compare.page(report, a.comparison_sha256, a.family, a.offset, a.limit)
            field = compare.PAGE_PIN
        else:
            args = (*args, a.max_package_bytes)
            result = (package_preview(*args, confirmed=True) if a.operation == 'preview'
                      else package_retain(*args, target=a.output, expected=a.expected_sha256,
                                          verify=a.operation == 'verify', confirmed=True))
            field = PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private model response comparison refused; inspect exact handoff and retained analysis bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
