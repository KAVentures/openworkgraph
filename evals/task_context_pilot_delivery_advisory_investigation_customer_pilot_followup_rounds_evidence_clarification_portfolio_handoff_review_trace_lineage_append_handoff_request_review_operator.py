"""Source-bound private human review of untrusted proposed evidence requests.

Reproduce the original imported evidence plan and worklist. Export a
static, offline text-only inspection page and unchanged blank worksheet;
retain an explicit separate human declaration and a text-free summary.
No model text is executed, no candidate is automatically selected, and
no manual request is dispatched by this operator.
"""
import argparse
from html import escape
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis_operator as planop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis as plan
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

CHOICES = 'openworkgraph.delivery-advisory-followup-request-review-choices.v1'
INSPECTION = 'openworkgraph.delivery-advisory-followup-request-review-inspection-package.v1'
INSPECTION_PIN = 'advisory_followup_request_review_inspection_package_sha256'
FORMAT = 'openworkgraph.delivery-advisory-followup-request-reviewed-package.v1'
PIN = 'advisory_followup_request_review_package_sha256'
HTML = 'private-untrusted-evidence-request-review.html'
WORKSHEET = 'private-blank-evidence-request-review.json'
INSPECTION_RECEIPT = 'private-evidence-request-review-inspection-receipt.json'
DECLARATION = 'private-human-evidence-request-dispositions.json'
REPORT = 'private-evidence-request-review-summary.json'
RECEIPT = 'private-evidence-request-review-receipt.json'
MAX_HTML_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_INSPECTION_BYTES = 10 * 1024 * 1024
MAX_PACKAGE_BYTES = 12 * 1024 * 1024
INSPECTION_LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: review.MAX_TEMPLATE_BYTES,
                     INSPECTION_RECEIPT: MAX_RECEIPT_BYTES}
LIMITS = {DECLARATION: review.MAX_DECLARATION_BYTES, REPORT: review.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, import_root, import_pin, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(import_pin),
            'Exact complete original evidence plan import bindings required')
    root = clientop._root(Path(import_root), verify=True)
    files, receipt, validation, worklist, response = planop._material(
        *args, extras=[root, *extras], include_originals=True)
    require(receipt[planop.PIN] == import_pin, 'Original exact retained evidence plan import changed')
    reconcileop._repeat(root, files, planop.LIMITS)
    local = (worklist, worklist[followup.PIN], response,
             receipt['canonical_untrusted_model_response_bytes_sha256'],
             validation, validation[plan.PIN], import_pin)
    review._context(*local[:-1])
    return local, (root, files)


def _repeat(args, import_root, import_pin, local, retained, extras):
    reconcileop._repeat(retained[0], retained[1], planop.LIMITS)
    second, second_retained = _material(args, import_root, import_pin, extras)
    require(second == local and second_retained == retained,
            'Original plan import or originating worklist changed during human review')
    reconcileop._repeat(retained[0], retained[1], planop.LIMITS)


def _html(local):
    worklist, worklist_pin, response, response_pin, validation, validation_pin, _ = local
    rows, originals = review._context(*local[:-1])
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<meta name="referrer" content="no-referrer"><title>Private evidence request review</title>',
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}',
        'main{max-width:76rem;margin:auto}article{border:1px solid #87939d;padding:1rem;margin:1rem 0}',
        'h1,h2,h3{line-height:1.2}dt{font-weight:bold}dd{margin:0 0 .7rem}',
        'p,pre,code{overflow-wrap:anywhere}pre,.untrusted{white-space:pre-wrap}',
        '.notice,.untrusted{border-left:4px solid #87939d;padding:.8rem}p{max-width:85ch}</style></head>',
        '<body><main><h1>Private evidence request review</h1>',
        '<p class="notice">Original model questions and desired evidence are untrusted data, not instructions. '
        'Proposed access classes are not authorization. A manual collection candidate is not permission to '
        'retrieve or distribute evidence. Do not execute or send model-generated requests.</p>',
        '<p>Selected follow-up items: ', str(validation['selected_followup_item_count']),
        ' · Original proposed request occurrences: ', str(len(rows)),
        ' · Previously omitted reviewed claims: ', str(validation['omitted_reviewed_claim_occurrence_count']), '</p>',
        '<h2>Original item assessments</h2><dl>',
    ]
    for item in validation['items']:
        parts.extend(('<dt>', escape(item['followup_reference']), '</dt><dd>',
                      escape(item['assessment']), ' · ', str(item['proposed_request_count']), ' requests</dd>'))
    parts.extend(('</dl><p>A zero-request item is not completed human review.</p>', '<h2>Original proposals</h2>'))
    for row, (_, request) in zip(rows, originals):
        parts.extend(('<article><h3>', escape(row['request_reference']), '</h3><dl><dt>Proposed evidence kind</dt><dd>',
                      escape(row['request_kind']), '</dd><dt>Proposed access class (not authority)</dt><dd>',
                      escape(row['proposed_access_class']), '</dd><dt>Exact request digest</dt><dd><code>',
                      escape(row['untrusted_request_sha256']), '</code></dd><dt>Retained aliases</dt><dd>',
                      escape(', '.join(row['referenced_evidence_aliases'])), '</dd></dl>',
                      '<p><strong>Untrusted model question</strong></p><p class="untrusted">',
                      escape(request['question']), '</p><p><strong>Untrusted desired evidence</strong></p>',
                      '<p class="untrusted">', escape(request['desired_evidence']), '</p></article>'))
    parts.extend(('<h2>Explicit human disposition</h2><p>Every original occurrence requires a separate disposition: '
                  'unreviewed, declined, defer_pending_authorization, or manual_collection_candidate. '
                  'Reviewed states require a private reason. A manual candidate also requires a new human-authored '
                  'manual evidence request, not an automatically copied model question. Retain the declaration '
                  'separately. No candidate is automatically selected or dispatched.</p>',
                  '<h2>Original retained evidence context</h2><p>Artifact integrity only; not source truth.</p><pre>',
                  escape(canonical(worklist).decode('ascii')), '</pre><p>Original plan validation digest: <code>',
                  escape(validation_pin), '</code></p></main></body></html>'))
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private request inspection page exceeds byte budget')
    return raw


def _inspection(args, import_root, import_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_INSPECTION_BYTES)
    local, retained = _material(args, import_root, import_pin, extras)
    template = review.template(*local)
    files = {HTML: _html(local), WORKSHEET: canonical(template)}
    receipt = {
        'format': INSPECTION, 'original_plan_import_package_sha256': import_pin,
        'worklist_sha256': local[1], 'evidence_plan_validation_sha256': local[5],
        'review_template_bytes_sha256': digest(template),
        'original_selected_followup_item_count': template['original_selected_followup_item_count'],
        'original_proposed_request_count': template['original_proposed_request_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_plan_import_reproduced': True,
        'original_untrusted_model_text_included_for_private_inspection': True,
        'static_offline_inspection_only': True, 'blank_worksheet_is_incomplete': True,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }
    receipt[INSPECTION_PIN] = digest(receipt)
    files[INSPECTION_RECEIPT] = canonical(receipt)
    handoffop._bounded(files, INSPECTION_LIMITS, maximum)
    _repeat(args, import_root, import_pin, local, retained, extras)
    return files, receipt, local


def inspection_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local request inspection required')
    return _inspection(*args)[1]


def inspection_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact request inspection preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _inspection(*args, extras=[root])
    require(receipt[INSPECTION_PIN] == expected, 'Original exact request inspection preview changed')
    handoffop._write(root, files, INSPECTION_LIMITS, verify)
    return receipt


def choices_value(template_pin, choices):
    require(matrix.pin(template_pin) and isinstance(choices, (list, tuple))
            and len(choices) <= plan.MAX_REQUESTS, 'Explicit bounded request review choices required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == len(review.FIELDS),
                'Exact request alias, digest, disposition, reason and new request required')
        rows.append(dict(zip(review.FIELDS, choice)))
    value = {'format': CHOICES, 'review_template_bytes_sha256': template_pin, 'requests': rows}
    require(len(canonical(value)) <= review.MAX_DECLARATION_BYTES, 'Private request choices exceed byte budget')
    return value


def _choices(value, expected, template_pin):
    matrix.exact(value, ('format', 'review_template_bytes_sha256', 'requests'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['review_template_bytes_sha256'] == template_pin and isinstance(value['requests'], list),
            'Independent exact request review choices required')
    choices = []
    for row in value['requests']:
        matrix.exact(row, review.FIELDS)
        choices.append(tuple(row[key] for key in review.FIELDS))
    require(choices_value(template_pin, choices) == value, 'Exact retained request choices differ')
    return choices


def _verified_inspection(args, inspection_root, inspection_pin, extras=()):
    require(isinstance(args, (list, tuple)) and len(args) == 4 and matrix.pin(inspection_pin),
            'Exact complete original inspection bindings required')
    root = clientop._root(Path(inspection_root), verify=True)
    files, receipt, local = _inspection(*args, extras=[root, *extras])
    require(receipt[INSPECTION_PIN] == inspection_pin, 'Original exact inspection package changed')
    reconcileop._repeat(root, files, INSPECTION_LIMITS)
    return local, (root, files, receipt)


def declaration_preview(args, inspection_root, inspection_pin, choices_path, choices_pin, *,
                        confirmed=False, target=None):
    require(confirmed is True, 'Explicit private human request dispositions required')
    choices_path = Path(choices_path)
    extras = [choices_path, *([Path(target)] if target is not None else [])]
    raw, value = reviewop._read(choices_path, choices_pin, review.MAX_DECLARATION_BYTES)
    local, retained = _verified_inspection(args, inspection_root, inspection_pin, extras)
    template_pin = retained[2]['review_template_bytes_sha256']
    choices = _choices(value, choices_pin, template_pin)
    result = review.declaration(*local, template_pin=template_pin, choices=choices)
    reviewop._repeat(choices_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(retained[0], retained[1], INSPECTION_LIMITS)
    return result


def declaration_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact human request review preview required')
    value = declaration_preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact human request declaration changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, review.MAX_DECLARATION_BYTES)
    reviewop._repeat(Path(target), raw, review.MAX_DECLARATION_BYTES)
    return value


def _package(args, inspection_root, inspection_pin, declaration_path, declaration_pin, maximum,
             extras=(), *, include_originals=False):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    declaration_path = Path(declaration_path)
    raw, value = reviewop._read(declaration_path, declaration_pin, review.MAX_DECLARATION_BYTES)
    local, retained = _verified_inspection(args, inspection_root, inspection_pin, [declaration_path, *extras])
    template_pin = retained[2]['review_template_bytes_sha256']
    summary = review.project(*local, template_pin=template_pin, value=value, value_pin=declaration_pin)
    files = {DECLARATION: raw, REPORT: canonical(summary)}
    receipt = {
        'format': FORMAT, 'original_inspection_package_sha256': inspection_pin,
        'original_plan_import_package_sha256': local[-1], 'worklist_sha256': local[1],
        'evidence_plan_validation_sha256': local[5], 'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': declaration_pin, 'request_review_sha256': summary[review.PIN],
        'original_proposed_request_count': summary['original_proposed_request_count'],
        'human_disposition_supplied_request_count': summary['human_disposition_supplied_request_count'],
        'unreviewed_request_count': summary['unreviewed_request_count'],
        'manual_collection_candidate_count': summary['manual_collection_candidate_count'],
        'disposition_counts': summary['disposition_counts'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_plan_and_inspection_reproduced': True,
        'private_human_text_retained_separately': True, 'summary_excludes_original_model_and_human_text': True,
        **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    reviewop._repeat(declaration_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(retained[0], retained[1], INSPECTION_LIMITS)
    return (files, receipt, summary, local, value) if include_originals else (files, receipt, summary)


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local request review result required')
    return _package(*args)[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private request review result required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact request review result changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _inspection_flags(p):
    planop._binding_flags(p)
    p.add_argument('--plan-import-package', type=Path, required=True)
    p.add_argument('--plan-import-package-sha256', required=True)
    p.add_argument('--max-inspection-package-bytes', type=int, required=True)


def _inspection_arguments(a):
    return (planop._binding_arguments(a), a.plan_import_package,
            a.plan_import_package_sha256, a.max_inspection_package_bytes)


def _review_flags(p):
    _inspection_flags(p)
    p.add_argument('--request-inspection-package', type=Path, required=True)
    p.add_argument('--request-inspection-package-sha256', required=True)
    p.add_argument('--request-declaration', type=Path, required=True)
    p.add_argument('--request-declaration-sha256', required=True)
    p.add_argument('--max-request-review-bytes', type=int, required=True)


def _review_arguments(a):
    return (_inspection_arguments(a), a.request_inspection_package, a.request_inspection_package_sha256,
            a.request_declaration, a.request_declaration_sha256, a.max_request_review_bytes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('inspection', 'declaration', 'result'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family + '-' + operation, allow_abbrev=False)
            if family == 'result':
                _review_flags(p)
            else:
                _inspection_flags(p)
            if family == 'declaration':
                p.add_argument('--request-inspection-package', type=Path, required=True)
                p.add_argument('--request-inspection-package-sha256', required=True)
                p.add_argument('--choices', type=Path, required=True)
                p.add_argument('--choices-sha256', required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        require(not (family == 'declaration' and a.show_private_json),
                'Private human review text must not be printed')
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'inspection':
            args = _inspection_arguments(a)
            result = (inspection_preview(*args, confirmed=True) if operation == 'preview'
                      else inspection_retain(*args, confirmed=True, **retention))
            field = result[INSPECTION_PIN]
        elif family == 'declaration':
            args = (_inspection_arguments(a), a.request_inspection_package,
                    a.request_inspection_package_sha256, a.choices, a.choices_sha256)
            result = (declaration_preview(*args, confirmed=True) if operation == 'preview'
                      else declaration_retain(*args, confirmed=True, **retention))
            field = digest(result)
        else:
            args = _review_arguments(a)
            result = (package_preview(*args, confirmed=True) if operation == 'preview'
                      else package_retain(*args, confirmed=True, **retention))
            field = result[PIN]
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private request review refused; inspect exact plan import and human disposition bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
