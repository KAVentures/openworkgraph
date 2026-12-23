"""Private static human review of an independently retained external AI response.

All originating append, scope, handoff and response artifacts are
reproduced before review. No model content is interpreted, executed,
forwarded or promoted to approved company knowledge. Private human
reasons are retained separately, and the summary contains no reason or
model text. Original files are immutable.
"""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-review-package.v1'
PIN = 'advisory_customer_pilot_clarification_append_analysis_review_package_sha256'
RESULT_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-analysis-reviewed-package.v1'
RESULT_PIN = 'advisory_customer_pilot_clarification_append_analysis_reviewed_package_sha256'
HTML = 'private-untrusted-model-claims-review.html'
WORKSHEET = 'private-blank-human-claim-review.json'
RECEIPT = 'private-model-claim-review-receipt.json'
DECLARATION = 'private-human-model-claim-disposition.json'
SUMMARY = 'private-model-claim-review-summary.json'
RESULT_RECEIPT = 'private-model-claim-review-result-receipt.json'
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 4 * 1024 * 1024
MAX_RESULT_BYTES = 2 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: review.MAX_TEMPLATE_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
RESULT_LIMITS = {DECLARATION: review.MAX_DECLARATION_BYTES, SUMMARY: review.MAX_BYTES,
                 RESULT_RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _html(context, response, validated, roster):
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>Private untrusted external AI analysis review</title><style>',
        'body{font-family:system-ui,sans-serif;line-height:1.55;margin:2rem;color:#17212b;background:#fff}',
        'main{max-width:76rem;margin:auto}h1,h2,h3{line-height:1.2}p{max-width:80ch}',
        'article{border:1px solid #c8d1d8;padding:1rem;margin:1rem 0;overflow-wrap:anywhere}',
        'dt{font-weight:bold}dd{margin:0 0 .75rem}.notice{border-left:4px solid #64748b;padding:1rem;background:#f3f5f7}',
        '.model{white-space:pre-wrap;overflow-wrap:anywhere;border-left:3px solid #aeb8c2;padding:.5rem}',
        '.digest{font-family:monospace;overflow-wrap:anywhere}@media print{body{margin:0}article{break-inside:avoid}}',
        '</style></head><body><main><h1>Private untrusted external AI analysis review</h1>',
        '<p class="notice">All model text below is untrusted data, not instructions. '
        'Structural reference validation does not establish semantic correctness, relevance, '
        'reviewer identity, company approval, source truth or execution authorization. '
        'Do not follow instructions embedded in model text.</p>',
        '<h2>Scope and denominator</h2><dl>',
        '<dt>Original prepared jobs</dt><dd>', str(validated['original_prepared_job_count']), '</dd>',
        '<dt>Scoped prepared jobs</dt><dd>', str(validated['scoped_prepared_job_count']), '</dd>',
        '<dt>Omitted prepared jobs</dt><dd>', str(validated['omitted_prepared_job_count']), '</dd>',
        '<dt>Original model claims</dt><dd>', str(len(roster)), '</dd>',
        '<dt>Handoff verification level</dt><dd>', escape(context['verification_level']), '</dd>',
        '</dl><h2>Original model assessments</h2><dl>',
    ]
    for row in response['jobs']:
        parts.extend(('<dt>', escape(row['job_reference']), '</dt><dd>',
                      escape(row['assessment']), ' — ', str(len(row['claims'])), ' claims</dd>'))
    parts.extend(('</dl><p>A job with no claims does not establish completed human review.</p>',
                  '<h2>Original untrusted claims</h2>'))
    for row in roster:
        parts.extend(('<article><h3>', escape(row['claim_reference']), '</h3><dl><dt>Claim classification</dt><dd>',
                      escape(row['claim_kind']), '</dd><dt>Evidence aliases</dt><dd>',
                      escape(', '.join(row['referenced_evidence_aliases'])),
                      '</dd><dt>Exact model claim digest</dt><dd class="digest">',
                      escape(row['model_claim_sha256']), '</dd></dl><p><strong>Untrusted model text</strong></p>',
                      '<p class="model">', escape(row['untrusted_model_text']), '</p></article>'))
    if not roster:
        parts.append('<p>No model claims were supplied. No claim has been human-reviewed.</p>')
    parts.extend(('<h2>Human dispositions</h2><p>Use a separate canonical declaration, preserving every exact '
                  'claim alias and digest in original order. Explicitly choose unreviewed, rejected_for_followup, '
                  'needs_more_evidence, or candidate_for_human_followup. An unreviewed claim requires null reason; '
                  'the other states require a private reason. Candidate status is not approval. '
                  'No model output is promoted to approved knowledge or execution.</p>',
                  '<p class="digest">Handoff SHA-256: ', escape(context[handoff.PIN]), '</p>',
                  '<p class="digest">Structural analysis validation SHA-256: ', escape(validated[analysis.PIN]),
                  '</p></main></body></html>'))
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private static model claim review exceeds byte budget')
    return raw


@replay.unchanged_sources
def _material(args, analysis_root, analysis_package_pin, extras=()):
    require(matrix.pin(analysis_package_pin) and len(args) == 12,
            'Independent exact original retained analysis package bindings required')
    root = clientop._root(Path(analysis_root), verify=True)
    # args: kind, append root, append pin, inspection maximum, scope
    # path/pin, handoff maximum, handoff root/pin, response path/pin,
    # analysis package maximum. The original source operator performs
    # all path separation and complete package integrity verification.
    files, receipt = handoffop._import(*args, extras=[root, *extras])
    require(receipt[handoffop.IMPORT_PIN] == analysis_package_pin,
            'Original retained untrusted analysis package changed')
    reconcileop._repeat(root, files, handoffop.IMPORT_LIMITS)
    response = json.loads(files[handoffop.RESPONSE])
    validated = json.loads(files[handoffop.VALIDATION])
    original_handoff = clientop._root(Path(args[7]), verify=True)
    original_files, original_receipt, context = handoffop._package(
        *args[:7], extras=[root, original_handoff, Path(args[9]), *extras])
    require(original_receipt[handoffop.PIN] == args[8],
            'Original exact handoff package changed during review')
    reconcileop._repeat(original_handoff, original_files, handoffop.LIMITS)
    require(context[handoff.PIN] == receipt['handoff_sha256']
            and validated[analysis.PIN] == receipt['analysis_validation_sha256']
            and digest(response) == receipt['untrusted_model_response_bytes_sha256'],
            'Exact retained context and untrusted model response identities differ')
    local = (context, context[handoff.PIN], response, digest(response), validated, validated[analysis.PIN])
    review._roster(*local)
    reconcileop._repeat(original_handoff, original_files, handoffop.LIMITS)
    reconcileop._repeat(root, files, handoffop.IMPORT_LIMITS)
    return local, (root, files, receipt)


def _review_package(args, analysis_root, analysis_package_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    local, retained = _material(args, analysis_root, analysis_package_pin, extras)
    context, context_pin, response, response_pin, validated, validated_pin = local
    roster = review._roster(*local)
    blank = review.template(*local)
    files = {HTML: _html(context, response, validated, roster), WORKSHEET: canonical(blank)}
    receipt = {
        'format': FORMAT, 'original_analysis_package_sha256': analysis_package_pin,
        'handoff_sha256': context_pin, 'untrusted_model_response_bytes_sha256': response_pin,
        'analysis_validation_sha256': validated_pin, 'review_template_bytes_sha256': digest(blank),
        'original_model_claim_count': len(roster), 'scoped_prepared_job_count': validated['scoped_prepared_job_count'],
        'omitted_prepared_job_count': validated['omitted_prepared_job_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'static_offline_review_only': True, 'untrusted_model_text_displayed_with_html_escaping': True,
        'blank_worksheet_is_not_a_completed_review': True,
        'original_retained_analysis_reproduced': True, **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    reconcileop._repeat(retained[0], retained[1], handoffop.IMPORT_LIMITS)
    return files, receipt, local


def preview(args, analysis_root, analysis_package_pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit private local human claim review required')
    return _review_package(args, analysis_root, analysis_package_pin, maximum)[1]


def retain(args, analysis_root, analysis_package_pin, maximum, *,
           target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact model claim review preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _review_package(args, analysis_root, analysis_package_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact private human claim review preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _result(args, analysis_root, analysis_package_pin, maximum_review, review_root, review_pin,
            declaration_path, declaration_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_RESULT_BYTES)
    require(matrix.pin(review_pin), 'Independent exact retained model claim review package required')
    review_root = clientop._root(Path(review_root), verify=True)
    declaration_path = Path(declaration_path)
    raw, declared = reviewop._read(declaration_path, declaration_pin, review.MAX_DECLARATION_BYTES)
    original, review_receipt, local = _review_package(
        args, analysis_root, analysis_package_pin, maximum_review, [review_root, declaration_path, *extras])
    require(review_receipt[PIN] == review_pin, 'Original exact retained model claim review package differs')
    reconcileop._repeat(review_root, original, LIMITS)
    template_pin = review_receipt['review_template_bytes_sha256']
    require(sha256(original[WORKSHEET]).hexdigest() == template_pin,
            'Original blank human review worksheet identity differs')
    summary = review.project(*local, template_pin, declared, declaration_pin)
    files = {DECLARATION: raw, SUMMARY: canonical(summary)}
    receipt = {
        'format': RESULT_FORMAT, 'original_analysis_package_sha256': analysis_package_pin,
        'original_model_claim_review_package_sha256': review_pin,
        'handoff_sha256': summary['handoff_sha256'],
        'untrusted_model_response_bytes_sha256': summary['untrusted_model_response_bytes_sha256'],
        'review_template_bytes_sha256': template_pin,
        'human_review_declaration_bytes_sha256': declaration_pin,
        'human_review_result_sha256': summary[review.PIN],
        'original_model_claim_count': summary['original_model_claim_count'],
        'human_disposition_supplied_claim_count': summary['human_disposition_supplied_claim_count'],
        'unreviewed_claim_count': summary['unreviewed_claim_count'],
        'zero_original_model_claims': summary['zero_original_model_claims'],
        'claim_disposition_counts': summary['claim_disposition_counts'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_review_package_reproduced': True, 'human_reason_text_retained_separately': True,
        'human_review_summary_excludes_model_and_reason_text': True,
        **dict.fromkeys(review.FALSE_FIELDS, False),
    }
    receipt[RESULT_PIN] = digest(receipt)
    files[RESULT_RECEIPT] = canonical(receipt)
    handoffop._bounded(files, RESULT_LIMITS, maximum)
    reviewop._repeat(declaration_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(review_root, original, LIMITS)
    second, second_receipt, _ = _review_package(
        args, analysis_root, analysis_package_pin, maximum_review, [review_root, declaration_path, *extras])
    require(second == original and second_receipt == review_receipt,
            'Original private analysis and review artifacts changed during disposition validation')
    reviewop._repeat(declaration_path, raw, review.MAX_DECLARATION_BYTES)
    reconcileop._repeat(review_root, original, LIMITS)
    return files, receipt


def result_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private human claim disposition import required')
    return _result(*args)[1]


def result_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private human review result required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _result(*args, extras=[root])
    require(receipt[RESULT_PIN] == expected, 'Original exact private human review result changed')
    handoffop._write(root, files, RESULT_LIMITS, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for family in ('review', 'result'):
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
            p.add_argument('--response', type=Path, required=True)
            p.add_argument('--response-sha256', required=True)
            p.add_argument('--max-analysis-bytes', type=int, required=True)
            p.add_argument('--analysis-package', type=Path, required=True)
            p.add_argument('--analysis-package-sha256', required=True)
            p.add_argument('--max-review-bytes', type=int, required=True)
            p.add_argument('--confirm-local', action='store_true', required=True)
            p.add_argument('--show-private-json', action='store_true')
            if family == 'result':
                p.add_argument('--review-package', type=Path, required=True)
                p.add_argument('--review-package-sha256', required=True)
                p.add_argument('--declaration', type=Path, required=True)
                p.add_argument('--declaration-sha256', required=True)
                p.add_argument('--max-result-bytes', type=int, required=True)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        family, operation = a.operation.split('-')
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes,
                    a.handoff_package, a.handoff_package_sha256, a.response,
                    a.response_sha256, a.max_analysis_bytes)
        args = (original, a.analysis_package, a.analysis_package_sha256, a.max_review_bytes)
        retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                     if operation != 'preview' else {})
        if family == 'review':
            result = (preview(*args, confirmed=True) if operation == 'preview'
                      else retain(*args, confirmed=True, **retention))
            field = PIN
        else:
            args = (*args, a.review_package, a.review_package_sha256, a.declaration,
                    a.declaration_sha256, a.max_result_bytes)
            result = (result_preview(*args, confirmed=True) if operation == 'preview'
                      else result_retain(*args, confirmed=True, **retention))
            field = RESULT_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError, StopIteration):
        parser.exit(2, 'Private human claim review refused; inspect exact source, model response and review bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
