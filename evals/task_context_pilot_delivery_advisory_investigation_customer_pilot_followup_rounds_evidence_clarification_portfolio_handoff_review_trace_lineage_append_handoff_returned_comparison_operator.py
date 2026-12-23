"""Source-bound comparison of multiple retained analysis imports.

Replay the common originating question package once, then reproduce
every independently pinned retained import using the original raw
bytes. Verify the entire explicit input roster and reread it before
returning. Do not select or rank any model response.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator as analysisop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator as questionop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions as questions
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

INDEX = 'openworkgraph.delivery-advisory-returned-analysis-comparison-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-analysis-comparison-package.v1'
PIN = 'advisory_returned_analysis_comparison_package_sha256'
REPORT = 'private-returned-analysis-comparison.json'
RECEIPT = 'private-returned-analysis-comparison-receipt.json'
MAX_INDEX_BYTES = 256 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 9 * 1024 * 1024
LIMITS = {REPORT: compare.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FIELDS = ('ordinal', 'raw_response_path', 'raw_response_bytes_sha256',
          'import_package_path', 'import_package_sha256', 'maximum_import_bytes')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def index(question_package_pin, entries):
    require(matrix.pin(question_package_pin) and isinstance(entries, (tuple, list))
            and 2 <= len(entries) <= compare.MAX_RESPONSES,
            'Explicit bounded retained analysis input population required')
    rows = []
    for ordinal, entry in enumerate(entries, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 5,
                'Exact raw response path/pin, retained import path/pin, and byte budget required')
        raw_path, raw_pin, package_path, package_pin, maximum = entry
        rows.append(dict(zip(FIELDS, (ordinal, str(raw_path), raw_pin, str(package_path), package_pin, maximum))))
    value = {'format': INDEX, 'original_question_package_sha256': question_package_pin, 'imports': rows}
    validate_index(value, digest(value), question_package_pin)
    return value


def validate_index(value, expected, question_pin):
    matrix.exact(value, ('format', 'original_question_package_sha256', 'imports'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == INDEX
            and matrix.pin(question_pin) and value['original_question_package_sha256'] == question_pin
            and isinstance(value['imports'], list) and 2 <= len(value['imports']) <= compare.MAX_RESPONSES
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact bounded private comparison index required')
    paths, raw_pins, package_pins, entries = [], set(), set(), []
    for ordinal, row in enumerate(value['imports'], 1):
        matrix.exact(row, FIELDS)
        raw_pin, package_pin = row['raw_response_bytes_sha256'], row['import_package_sha256']
        require(matrix.integer(row['ordinal'], 1, compare.MAX_RESPONSES) == ordinal
                and matrix.pin(raw_pin) and matrix.pin(package_pin)
                and raw_pin not in raw_pins and package_pin not in package_pins,
                'Exact distinct retained import roster required')
        raw_pins.add(raw_pin)
        package_pins.add(package_pin)
        raw_path = Path(profile._path(row['raw_response_path']))
        package_path = Path(profile._path(row['import_package_path']))
        maximum = matrix.integer(row['maximum_import_bytes'], 1, analysisop.MAX_PACKAGE_BYTES)
        paths.extend((raw_path, package_path))
        entries.append((raw_path, raw_pin, package_path, package_pin, maximum))
    operator._separate(paths)
    return entries, paths


def project(value, expected, question_pin, index_pin, supplied, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    report = compare.project(value, expected, question_pin, index_pin, supplied)
    files = {REPORT: canonical(report)}
    receipt = {
        'format': FORMAT, 'original_question_package_sha256': question_pin,
        'question_context_sha256': expected, 'private_analysis_index_sha256': index_pin,
        'returned_analysis_comparison_sha256': report[compare.PIN],
        'supplied_response_count': report['supplied_response_count'],
        'distinct_canonical_response_count': report['distinct_canonical_response_count'],
        'selected_human_question_count': report['selected_human_question_count'],
        'question_response_membership_count': report['question_response_membership_count'],
        'claim_occurrence_count': report['claim_occurrence_count'],
        'distinct_question_local_exact_claim_count': report['distinct_question_local_exact_claim_count'],
        'quote_occurrence_count': report['quote_occurrence_count'],
        'quote_byte_membership_count': report['quote_byte_membership_count'],
        'distinct_quoted_byte_count': report['distinct_quoted_byte_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'private_input_paths_and_original_model_text_not_copied': True,
        'separate_human_review_and_source_verification_required': True,
        **dict.fromkeys(compare.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    return files, receipt, report


@replay.unchanged_sources
def _material(args, question_root, question_pin, index_path, index_pin, maximum, extras=(), *, include_originals=False):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(question_pin),
            'Exact complete original question package bindings required')
    root = clientop._root(Path(question_root), verify=True)
    index_path = Path(profile._path(str(index_path)))
    raw_index, value_index = reviewop._read(index_path, index_pin, MAX_INDEX_BYTES)
    entries, paths = validate_index(value_index, index_pin, question_pin)
    protected = [root, index_path, *paths, *map(Path, extras)]
    operator._separate(protected)
    question_files, question_receipt, value = questionop._package(*args, extras=protected)
    require(question_receipt[questionop.PIN] == question_pin,
            'Original exact retained question package changed')
    reconcileop._repeat(root, question_files, questionop.LIMITS)
    supplied, retained = [], []
    expected = value[questions.PIN]
    for raw_path, raw_pin, package_path, package_pin, budget in entries:
        raw = storage._private_bytes(raw_path, analysisop.MAX_RAW_BYTES)
        require(sha256(raw).hexdigest() == raw_pin, 'Exact original raw response changed')
        package_root = clientop._root(package_path, verify=True)
        files, receipt, _ = analysisop.project(
            value, expected, question_pin, question_receipt['response_schema_bytes_sha256'],
            question_receipt['blank_response_bytes_sha256'], raw, raw_pin, budget)
        require(receipt[analysisop.PIN] == package_pin, 'Exact original retained analysis import changed')
        reconcileop._repeat(package_root, files, analysisop.LIMITS)
        response = json.loads(files[analysisop.CANONICAL])
        supplied.append((package_pin, raw_pin, response, receipt['canonical_model_response_bytes_sha256']))
        retained.append((raw_path, raw, package_root, files))
    files, receipt, report = project(value, expected, question_pin, index_pin, supplied, maximum)
    for raw_path, raw, package_root, original in retained:
        require(storage._private_bytes(raw_path, analysisop.MAX_RAW_BYTES) == raw,
                'Original raw analysis changed during comparison')
        reconcileop._repeat(package_root, original, analysisop.LIMITS)
    reconcileop._repeat(root, question_files, questionop.LIMITS)
    reviewop._repeat(index_path, raw_index, MAX_INDEX_BYTES)
    if include_originals:
        return files, receipt, report, value, supplied
    return files, receipt, report


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local returned analysis comparison required')
    return _material(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _material(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact comparison preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    questionop._package_flags(p)
    p.add_argument('--question-package', type=Path, required=True)
    p.add_argument('--question-package-sha256', required=True)
    p.add_argument('--returned-analysis-index', type=Path, required=True)
    p.add_argument('--returned-analysis-index-sha256', required=True)
    p.add_argument('--max-returned-comparison-bytes', type=int, required=True)


def _binding_arguments(a):
    return (questionop._package_arguments(a), a.question_package, a.question_package_sha256,
            a.returned_analysis_index, a.returned_analysis_index_sha256, a.max_returned_comparison_bytes)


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
            p.add_argument('--comparison-sha256', required=True)
            p.add_argument('--family', choices=compare.FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = _binding_arguments(a)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private comparison page disclosure required')
            _, _, report = _material(*args)
            result = compare.page(report, a.comparison_sha256, a.family, a.offset, a.limit)
            field = result[compare.PAGE_PIN]
        else:
            result = (preview(*args, confirmed=True) if a.operation == 'preview'
                      else retain(*args, target=a.output, expected=a.expected_sha256,
                                  verify=a.operation == 'verify', confirmed=True))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private returned analysis comparison refused; inspect exact question and retained import bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
