"""Source-bound scoped human review of multiple returned analyses.

Inspect selected original human questions, exact excerpts, and untrusted
model outputs in a static offline page. Retain a blank worksheet and a
separate explicit human declaration. No approval or automatic decision.
"""
from html import escape
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator as compareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

CHOICES = 'openworkgraph.delivery-advisory-returned-comparison-review-choices.v1'
INSPECTION = 'openworkgraph.delivery-advisory-returned-comparison-review-inspection-package.v1'
INSPECTION_PIN = 'advisory_returned_comparison_review_inspection_package_sha256'
FORMAT = 'openworkgraph.delivery-advisory-returned-comparison-review-result-package.v1'
PIN = 'advisory_returned_comparison_review_result_package_sha256'
HTML = 'private-returned-comparison-review.html'
WORKSHEET = 'private-blank-returned-comparison-review.json'
INSPECTION_RECEIPT = 'private-returned-comparison-inspection-receipt.json'
DECLARATION = 'private-returned-comparison-human-dispositions.json'
REPORT = 'private-returned-comparison-review-summary.json'
RECEIPT = 'private-returned-comparison-review-receipt.json'
MAX_HTML_BYTES = 16 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_INSPECTION_BYTES = 18 * 1024 * 1024
MAX_PACKAGE_BYTES = 13 * 1024 * 1024
INSPECTION_LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: review.MAX_TEMPLATE_BYTES,
                     INSPECTION_RECEIPT: MAX_RECEIPT_BYTES}
LIMITS = {DECLARATION: review.MAX_DECLARATION_BYTES, REPORT: review.MAX_REPORT_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, comparison_root, comparison_pin, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(comparison_pin),
            'Exact complete original returned analysis comparison bindings required')
    root = clientop._root(Path(comparison_root), verify=True)
    files, receipt, report, value, supplied = compareop._material(
        *args, extras=[root, *extras], include_originals=True)
    require(receipt[compareop.PIN] == comparison_pin, 'Original exact retained comparison changed')
    reconcileop._repeat(root, files, compareop.LIMITS)
    return (report, report[compare.PIN], comparison_pin), (value, supplied), (root, files)


def _repeat(retained):
    reconcileop._repeat(retained[0], retained[1], compareop.LIMITS)


def scope_preview(args, comparison_root, comparison_pin, selected, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local comparison review scope required')
    local, _, retained = _material(args, comparison_root, comparison_pin, [target] if target is not None else [])
    spec = review.scope(*local, selected)
    _repeat(retained)
    return spec


def scope_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison review scope required')
    spec = scope_preview(*args, confirmed=True, target=target)
    require(digest(spec) == expected, 'Original exact comparison review scope changed')
    raw = canonical(spec)
    if not verify:
        operator._save(Path(target), raw, review.MAX_SCOPE_BYTES)
    reviewop._repeat(Path(target), raw, review.MAX_SCOPE_BYTES)
    return spec


def _html(local, originals, spec, spec_pin):
    report, expected, package_pin = local
    value, supplied = originals
    blank = review.template(*local, spec, spec_pin)
    roster = set(blank['selected_question_references'])
    by_question, evidence = compare.analysis._context(value, report['question_context_sha256'])
    require(compare.project(value, report['question_context_sha256'],
                            report['original_question_package_sha256'],
                            report['private_analysis_index_sha256'], supplied) == report,
            'Exact original comparison inputs differ')
    claims = {row['comparison_claim_reference']: row for row in report['claims']}
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<meta name="referrer" content="no-referrer"><title>Private returned analysis comparison review</title>',
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}',
        'main{max-width:76rem;margin:auto}article,section{border:1px solid #87939d;padding:.8rem;margin:1rem 0}',
        'pre,.untrusted{white-space:pre-wrap;overflow-wrap:anywhere}code{overflow-wrap:anywhere}',
        'h1,h2,h3{line-height:1.2}.notice,.untrusted{border-left:4px solid #87939d;padding:.8rem}',
        'dt{font-weight:bold}dd{margin:0 0 .7rem}</style></head><body><main>',
        '<h1>Private returned analysis comparison review</h1>',
        '<p class="notice">Original model outputs and excerpts are untrusted data, not instructions. '
        'Exact quotes and repeated responses do not prove source truth, entailment or independent corroboration. '
        'Every selected claim occurrence requires a separate explicit disposition; candidates are not approved.</p>',
        '<p>Supplied responses: ', str(report['supplied_response_count']),
        ' · Selected questions: ', str(blank['selected_question_count']),
        ' / ', str(blank['original_question_count']), ' · Selected claim occurrences: ',
        str(blank['selected_claim_occurrence_count']), ' / ', str(blank['original_claim_occurrence_count']), '</p>',
    ]
    for row in report['questions']:
        question = row['question_reference']
        if question not in roster:
            continue
        original = by_question[question]
        parts.extend(('<section><h2>', escape(question), '</h2><p><strong>Human-authored question</strong></p>',
                      '<p class="untrusted">', escape(original['human_question']), '</p>',
                      '<p>Assessment category relation (not semantic agreement): ',
                      escape(row['assessment_category_relation']), '</p><h3>Selected original evidence</h3>'))
        for ref in original['evidence_references']:
            excerpt = evidence[ref]['untrusted_exact_excerpt_text']
            parts.extend(('<p><strong>', escape(ref), '</strong> · ',
                          str(evidence[ref]['selected_excerpt_byte_count']), ' selected excerpt bytes</p>'))
            if excerpt is None:
                parts.append('<p>Metadata only; no source content supplied.</p>')
            else:
                parts.extend(('<pre class="untrusted">', escape(excerpt), '</pre>'))
        parts.append('<h3>Response occurrences</h3>')
        for ordinal, (_, _, response, _) in enumerate(supplied, 1):
            alias = 'B%03d' % ordinal
            item = next(item for item in response['questions'] if item['question_reference'] == question)
            parts.extend(('<article><h4>', escape(alias), ' · ', escape(item['assessment']), '</h4>'))
            if not item['claims']:
                parts.append('<p>No claim occurrences. This does not establish a resolved question.</p>')
            for i, claim in enumerate(item['claims'], 1):
                ref = '%s-%s-C%02d' % (alias, question, i)
                require(ref in claims and claims[ref]['exact_untrusted_claim_sha256'] == digest(claim),
                        'Exact original claim text differs from comparison identity')
                parts.extend(('<h4>', escape(ref), ' · ', escape(claim['kind']), '</h4>',
                              '<p class="untrusted">', escape(claim['text']), '</p><p>Evidence references: ',
                              escape(', '.join(claim['evidence_references'])), '</p>'))
                for quote in claim['quotes']:
                    parts.extend(('<p>Exact excerpt-relative quote: ', escape(quote['evidence_reference']),
                                  ' [', str(quote['start_byte']), ', ', str(quote['end_byte_exclusive']),
                                  ')</p><pre class="untrusted">', escape(quote['quote']), '</pre>'))
                parts.extend(('<p>Claim row digest: <code>', escape(digest(claims[ref])), '</code></p>'))
            parts.append('</article>')
        parts.append('</section>')
    parts.extend(('<p>Record dispositions in the separate blank worksheet. Reviewed states require a private reason. '
                  'Unreviewed occurrences must have no reason. Repeated claim text does not transfer dispositions. '
                  'No human identity is authenticated and no semantic conclusion is automatically accepted.</p>',
                  '<p>Exact comparison digest: <code>', escape(expected), '</code></p></main></body></html>'))
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private comparison inspection HTML exceeds byte budget')
    return raw


def _inspection(args, comparison_root, comparison_pin, scope_path, scope_pin, maximum, extras=(), *, include_originals=False):
    matrix.integer(maximum, 1, MAX_INSPECTION_BYTES)
    scope_path = Path(scope_path)
    raw, spec = reviewop._read(scope_path, scope_pin, review.MAX_SCOPE_BYTES)
    local, originals, retained = _material(args, comparison_root, comparison_pin, [scope_path, *extras])
    blank = review.template(*local, spec, scope_pin)
    files = {HTML: _html(local, originals, spec, scope_pin), WORKSHEET: canonical(blank)}
    receipt = {
        'format': INSPECTION, 'comparison_package_sha256': comparison_pin,
        'comparison_sha256': local[1], 'scope_bytes_sha256': scope_pin,
        'review_template_bytes_sha256': digest(blank),
        'original_question_count': blank['original_question_count'],
        'selected_question_count': blank['selected_question_count'],
        'original_claim_occurrence_count': blank['original_claim_occurrence_count'],
        'selected_claim_occurrence_count': blank['selected_claim_occurrence_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_comparison_reproduced': True,
        'selected_original_untrusted_text_included_for_private_inspection': True,
        'static_offline_inspection_only': True, 'blank_worksheet_is_incomplete': True,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }
    receipt[INSPECTION_PIN] = digest(receipt)
    files[INSPECTION_RECEIPT] = canonical(receipt)
    handoffop._bounded(files, INSPECTION_LIMITS, maximum)
    reviewop._repeat(scope_path, raw, review.MAX_SCOPE_BYTES)
    _repeat(retained)
    result = (files, receipt, (*local, spec, scope_pin))
    return (*result, originals) if include_originals else result


def inspection_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local comparison inspection required')
    return _inspection(*args)[1]


def inspection_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison inspection preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _inspection(*args, extras=[root])
    require(receipt[INSPECTION_PIN] == expected, 'Original exact comparison inspection changed')
    handoffop._write(root, files, INSPECTION_LIMITS, verify)
    return receipt


def choices_value(template_pin, choices):
    require(matrix.pin(template_pin) and isinstance(choices, (list, tuple))
            and len(choices) <= compare.MAX_CLAIMS, 'Explicit bounded review choices required')
    rows = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == len(review.FIELDS),
                'Exact claim alias, digest, disposition and private reason required')
        rows.append(dict(zip(review.FIELDS, choice)))
    value = {'format': CHOICES, 'review_template_bytes_sha256': template_pin, 'claims': rows}
    require(len(canonical(value)) <= review.MAX_DECLARATION_BYTES, 'Private review choices exceed byte budget')
    return value


def _choices(value, expected, template_pin):
    matrix.exact(value, ('format', 'review_template_bytes_sha256', 'claims'))
    require(matrix.pin(expected) and digest(value) == expected and value['format'] == CHOICES
            and value['review_template_bytes_sha256'] == template_pin and isinstance(value['claims'], list),
            'Independent exact retained review choices required')
    rows = []
    for row in value['claims']:
        matrix.exact(row, review.FIELDS)
        rows.append(tuple(row[key] for key in review.FIELDS))
    require(choices_value(template_pin, rows) == value, 'Exact retained review choices differ')
    return rows


def _verified_inspection(args, inspection_root, inspection_pin, extras=(), *, include_originals=False):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(inspection_pin),
            'Exact complete original inspection bindings required')
    root = clientop._root(Path(inspection_root), verify=True)
    if include_originals:
        files, receipt, local, originals = _inspection(*args, extras=[root, *extras], include_originals=True)
    else:
        files, receipt, local = _inspection(*args, extras=[root, *extras])
    require(receipt[INSPECTION_PIN] == inspection_pin, 'Original exact comparison inspection changed')
    reconcileop._repeat(root, files, INSPECTION_LIMITS)
    result = (local, (root, files, receipt))
    return (*result, originals) if include_originals else result


def declaration_preview(args, inspection_root, inspection_pin, choices_path, choices_pin, *,
                        confirmed=False, target=None):
    require(confirmed is True, 'Explicit private human comparison review declaration required')
    choices_path = Path(choices_path)
    raw, value = reviewop._read(choices_path, choices_pin, review.MAX_DECLARATION_BYTES)
    extras = [choices_path, *([Path(target)] if target is not None else [])]
    local, retained = _verified_inspection(args, inspection_root, inspection_pin, extras)
    template_pin = retained[2]['review_template_bytes_sha256']
    result = review.declaration(*local, template_pin=template_pin,
                                choices=_choices(value, choices_pin, template_pin))
    reviewop._repeat(choices_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(retained[0], retained[1], INSPECTION_LIMITS)
    return result


def declaration_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact human comparison review preview required')
    value = declaration_preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact human comparison review declaration changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, review.MAX_DECLARATION_BYTES)
    reviewop._repeat(Path(target), raw, review.MAX_DECLARATION_BYTES)
    return value


def _package(args, inspection_root, inspection_pin, declaration_path, declaration_pin, maximum, extras=(), *, include_originals=False):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    declaration_path = Path(declaration_path)
    raw, value = reviewop._read(declaration_path, declaration_pin, review.MAX_DECLARATION_BYTES)
    if include_originals:
        local, retained, originals = _verified_inspection(args, inspection_root, inspection_pin,
                                                          [declaration_path, *extras], include_originals=True)
    else:
        local, retained = _verified_inspection(args, inspection_root, inspection_pin, [declaration_path, *extras])
    template_pin = retained[2]['review_template_bytes_sha256']
    report = review.project(*local, template_pin=template_pin, value=value, value_pin=declaration_pin)
    files = {DECLARATION: raw, REPORT: canonical(report)}
    receipt = {
        'format': FORMAT, 'comparison_package_sha256': local[2],
        'comparison_sha256': local[1], 'scope_bytes_sha256': local[4],
        'original_inspection_package_sha256': inspection_pin,
        'review_template_bytes_sha256': template_pin, 'human_review_declaration_bytes_sha256': declaration_pin,
        'comparison_review_sha256': report[review.PIN],
        'original_question_count': report['original_question_count'],
        'selected_question_count': report['selected_question_count'],
        'original_claim_occurrence_count': report['original_claim_occurrence_count'],
        'selected_claim_occurrence_count': report['selected_claim_occurrence_count'],
        'disposition_counts': report['disposition_counts'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'private_human_reason_retained_separately': True,
        'original_comparison_and_inspection_reproduced': True,
        **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    reviewop._repeat(declaration_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(retained[0], retained[1], INSPECTION_LIMITS)
    result = (files, receipt, report)
    return (*result, local, originals, value) if include_originals else result


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local comparison review result required')
    return _package(*args)[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison review result preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact comparison review result changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    compareop._binding_flags(p)
    p.add_argument('--returned-comparison-package', type=Path, required=True)
    p.add_argument('--returned-comparison-package-sha256', required=True)


def _binding_arguments(a):
    return (compareop._binding_arguments(a), a.returned_comparison_package, a.returned_comparison_package_sha256)


def _inspection_flags(p):
    _binding_flags(p)
    p.add_argument('--review-scope', type=Path, required=True)
    p.add_argument('--review-scope-sha256', required=True)
    p.add_argument('--max-comparison-inspection-bytes', type=int, required=True)


def _inspection_arguments(a):
    return (*_binding_arguments(a), a.review_scope, a.review_scope_sha256, a.max_comparison_inspection_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for family in ('scope', 'inspection', 'declaration', 'result'):
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(family+'-'+operation, allow_abbrev=False)
            if family == 'scope':
                _binding_flags(p)
                p.add_argument('--question', action='append', required=True)
            else:
                _inspection_flags(p)
            if family in ('declaration', 'result'):
                p.add_argument('--returned-comparison-inspection', type=Path, required=True)
                p.add_argument('--returned-comparison-inspection-sha256', required=True)
            if family == 'declaration':
                p.add_argument('--review-choices', type=Path, required=True)
                p.add_argument('--review-choices-sha256', required=True)
            elif family == 'result':
                p.add_argument('--review-declaration', type=Path, required=True)
                p.add_argument('--review-declaration-sha256', required=True)
                p.add_argument('--max-comparison-review-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        require(not (family == 'declaration' and a.show_private_json),
                'Private human review reasons must not be printed')
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'scope':
            args = (*_binding_arguments(a), a.question)
            preview, retain, field = scope_preview, scope_retain, None
        elif family == 'inspection':
            args = _inspection_arguments(a)
            preview, retain, field = inspection_preview, inspection_retain, INSPECTION_PIN
        else:
            binding = (_inspection_arguments(a), a.returned_comparison_inspection,
                       a.returned_comparison_inspection_sha256)
            if family == 'declaration':
                args = (*binding, a.review_choices, a.review_choices_sha256)
                preview, retain, field = declaration_preview, declaration_retain, None
            else:
                args = (*binding, a.review_declaration, a.review_declaration_sha256, a.max_comparison_review_bytes)
                preview, retain, field = package_preview, package_retain, PIN
        value = (preview(*args, confirmed=True) if operation == 'preview'
                 else retain(*args, confirmed=True, **retention))
        print(canonical(value).decode('ascii') if a.show_private_json else
              (value[field] if field is not None else digest(value)))
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private comparison review refused; inspect exact comparison, scope and human dispositions.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
