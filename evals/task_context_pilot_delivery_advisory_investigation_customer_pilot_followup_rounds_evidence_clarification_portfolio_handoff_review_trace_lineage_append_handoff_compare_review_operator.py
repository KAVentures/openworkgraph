"""Source-bound local human review of multiple retained external AI responses.

Review every original claim occurrence separately, including exact
repetitions across distinct responses. The comparison and original
analysis imports are independently reproduced. Human reasons remain
separate and private; the summary is text-free and nonauthorizing.
"""
import argparse
import json
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_operator as compareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

CHOICES = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-choices.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-package.v1'
PIN = 'advisory_customer_pilot_clarification_append_comparison_review_package_sha256'
DECLARATION = 'private-comparison-human-dispositions.json'
REPORT = 'private-comparison-human-review-summary.json'
RECEIPT = 'private-comparison-human-review-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 12 * 1024 * 1024
LIMITS = {DECLARATION: review.MAX_SPEC_BYTES, REPORT: review.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(args, comparison_root, comparison_pin, extras=(), *, include_context=False):
    require(isinstance(args, (tuple, list)) and len(args) == 7 and matrix.pin(comparison_pin),
            'Exact complete original comparison package bindings required')
    root = clientop._root(Path(comparison_root), verify=True)
    protected = [root, *map(Path, extras)]
    context = None
    if include_context:
        original, handoff_root, handoff_pin, index_path, index_pin, input_maximum, maximum = args
        report, total, context, _ = compareop._material(
            original, handoff_root, handoff_pin, index_path, index_pin, input_maximum,
            extras=protected, include_originals=True)
        files, receipt = compareop._package_from_report(report, total, handoff_pin, index_pin,
                                                         input_maximum, maximum)
    else:
        files, receipt = compareop._package(*args, extras=protected)
    require(receipt[compareop.PIN] == comparison_pin, 'Original exact comparison package changed')
    reconcileop._repeat(root, files, compareop.LIMITS)
    report = json.loads(files[compareop.REPORT])
    require(report[compare.PIN] == receipt['response_comparison_sha256'],
            'Exact comparison report identity differs from retained receipt')
    retained = (root, files, receipt)
    if include_context:
        require(context[handoff.PIN] == report['handoff_sha256'],
                'Exact original comparison evidence context differs')
        return report, retained, context
    return report, retained


def _repeat(args, comparison_root, comparison_pin, retained, extras):
    root, files, receipt = retained
    reconcileop._repeat(root, files, compareop.LIMITS)
    _, second = _context(args, comparison_root, comparison_pin, extras)
    require(second == retained, 'Original source handoff or analysis comparison changed during review')
    reconcileop._repeat(root, files, compareop.LIMITS)


def template_preview(args, comparison_root, comparison_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local comparison review required')
    extras = [Path(target)] if target is not None else []
    report, retained = _context(args, comparison_root, comparison_pin, extras)
    result = review.template(report, report[compare.PIN], comparison_pin)
    _repeat(args, comparison_root, comparison_pin, retained, extras)
    return result


def _retain_value(value, target, expected, limit, verify):
    require(matrix.pin(expected) and digest(value) == expected,
            'Original exact private canonical review preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, limit)
    reviewop._repeat(Path(target), raw, limit)
    return value


def template_retain(args, comparison_root, comparison_pin, *, target, expected, verify=False, confirmed=False):
    value = template_preview(args, comparison_root, comparison_pin, confirmed=confirmed, target=target)
    return _retain_value(value, target, expected, review.MAX_TEMPLATE_BYTES, verify)


def choices_value(template_pin, choices):
    require(matrix.pin(template_pin) and isinstance(choices, (list, tuple))
            and len(choices) <= compare.MAX_CLAIMS,
            'Explicit bounded human comparison review choices required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == len(review.FIELDS),
                'Exact occurrence alias, claim digest, disposition and nullable reason required')
        rows.append(dict(zip(review.FIELDS, choice)))
    result = {'format': CHOICES, 'review_template_bytes_sha256': template_pin, 'claims': rows}
    require(len(canonical(result)) <= review.MAX_SPEC_BYTES, 'Private review choices exceed byte budget')
    return result


def _choices(value, expected, template_pin):
    matrix.exact(value, ('format', 'review_template_bytes_sha256', 'claims'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['review_template_bytes_sha256'] == template_pin and isinstance(value['claims'], list),
            'Independent exact private human comparison review choices required')
    choices = []
    for row in value['claims']:
        matrix.exact(row, review.FIELDS)
        choices.append(tuple(row[key] for key in review.FIELDS))
    require(choices_value(template_pin, choices) == value, 'Exact private comparison review choices differ')
    return choices


def declaration_preview(args, comparison_root, comparison_pin, template_path, template_pin,
                        choices_path, choices_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private human comparison disposition required')
    template_path, choices_path = Path(template_path), Path(choices_path)
    extras = [template_path, choices_path, *([Path(target)] if target is not None else [])]
    raw_template, blank = reviewop._read(template_path, template_pin, review.MAX_TEMPLATE_BYTES)
    raw_choices, value = reviewop._read(choices_path, choices_pin, review.MAX_SPEC_BYTES)
    choices = _choices(value, choices_pin, template_pin)
    report, retained = _context(args, comparison_root, comparison_pin, extras)
    require(review.template(report, report[compare.PIN], comparison_pin) == blank,
            'Original retained blank comparison worksheet differs from exact reproduction')
    result = review.declaration(report, report[compare.PIN], comparison_pin, template_pin, choices)
    reviewop._repeat(template_path, raw_template, review.MAX_TEMPLATE_BYTES)
    reviewop._repeat(choices_path, raw_choices, review.MAX_SPEC_BYTES)
    _repeat(args, comparison_root, comparison_pin, retained, extras)
    reviewop._repeat(template_path, raw_template, review.MAX_TEMPLATE_BYTES)
    reviewop._repeat(choices_path, raw_choices, review.MAX_SPEC_BYTES)
    return result


def declaration_retain(*args, target, expected, verify=False, confirmed=False):
    value = declaration_preview(*args, confirmed=confirmed, target=target)
    return _retain_value(value, target, expected, review.MAX_SPEC_BYTES, verify)


def _package(args, comparison_root, comparison_pin, template_path, template_pin,
             declaration_path, declaration_pin, maximum, extras=(), *, include_context=False):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    template_path, declaration_path = Path(template_path), Path(declaration_path)
    protected = [template_path, declaration_path, *extras]
    raw_template, blank = reviewop._read(template_path, template_pin, review.MAX_TEMPLATE_BYTES)
    raw, declared = reviewop._read(declaration_path, declaration_pin, review.MAX_SPEC_BYTES)
    local = _context(args, comparison_root, comparison_pin, protected, include_context=include_context)
    report, retained = local[:2]
    require(review.template(report, report[compare.PIN], comparison_pin) == blank,
            'Original retained comparison review worksheet differs from exact reproduction')
    summary = review.project(report, report[compare.PIN], comparison_pin, template_pin, declared, declaration_pin)
    files = {DECLARATION: raw, REPORT: canonical(summary)}
    receipt = {
        'format': FORMAT, 'original_comparison_package_sha256': comparison_pin,
        'comparison_sha256': summary['comparison_sha256'],
        'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': declaration_pin,
        'comparison_review_sha256': summary[review.PIN],
        'original_response_count': summary['original_response_count'],
        'original_claim_occurrence_count': summary['original_claim_occurrence_count'],
        'human_disposition_supplied_occurrence_count': summary['human_disposition_supplied_occurrence_count'],
        'unreviewed_occurrence_count': summary['unreviewed_occurrence_count'],
        'disposition_counts': summary['disposition_counts'],
        'scoped_prepared_job_count': summary['scoped_prepared_job_count'],
        'omitted_prepared_job_count': summary['omitted_prepared_job_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_comparison_and_individual_analysis_packages_reproduced': True,
        'human_reason_text_retained_separately': True,
        'model_and_reason_text_not_in_summary': True,
        **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    reviewop._repeat(template_path, raw_template, review.MAX_TEMPLATE_BYTES)
    reviewop._repeat(declaration_path, raw, review.MAX_SPEC_BYTES)
    _repeat(args, comparison_root, comparison_pin, retained, protected)
    reviewop._repeat(template_path, raw_template, review.MAX_TEMPLATE_BYTES)
    reviewop._repeat(declaration_path, raw, review.MAX_SPEC_BYTES)
    return (files, receipt, summary, report, local[2]) if include_context else (files, receipt, summary)


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private comparison review result required')
    return _package(*args)[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison review preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact comparison review preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('template', 'declaration', 'result'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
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
            p.add_argument('--max-comparison-bytes', type=int, required=True)
            p.add_argument('--comparison-package', type=Path, required=True)
            p.add_argument('--comparison-package-sha256', required=True)
            p.add_argument('--confirm-local', action='store_true', required=True)
            p.add_argument('--show-private-json', action='store_true')
            if family != 'template':
                p.add_argument('--template', type=Path, required=True)
                p.add_argument('--template-sha256', required=True)
            if family == 'declaration':
                p.add_argument('--choices', type=Path, required=True)
                p.add_argument('--choices-sha256', required=True)
            if family == 'result':
                p.add_argument('--declaration', type=Path, required=True)
                p.add_argument('--declaration-sha256', required=True)
                p.add_argument('--max-review-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        require(not (family == 'declaration' and a.show_private_json),
                'Private declaration reason text must not be printed')
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes)
        comparison = (original, a.handoff_package, a.handoff_package_sha256, a.comparison_index,
                      a.comparison_index_sha256, a.max_analysis_input_bytes, a.max_comparison_bytes)
        args = (comparison, a.comparison_package, a.comparison_package_sha256)
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'template':
            result = (template_preview(*args, confirmed=True) if operation == 'preview'
                      else template_retain(*args, confirmed=True, **retention))
            field = digest(result)
        elif family == 'declaration':
            args = (*args, a.template, a.template_sha256, a.choices, a.choices_sha256)
            result = (declaration_preview(*args, confirmed=True) if operation == 'preview'
                      else declaration_retain(*args, confirmed=True, **retention))
            field = digest(result)
        else:
            args = (*args, a.template, a.template_sha256, a.declaration, a.declaration_sha256, a.max_review_bytes)
            result = (package_preview(*args, confirmed=True) if operation == 'preview'
                      else package_retain(*args, confirmed=True, **retention))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private comparison review refused; inspect exact comparison, worksheet and human disposition bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
