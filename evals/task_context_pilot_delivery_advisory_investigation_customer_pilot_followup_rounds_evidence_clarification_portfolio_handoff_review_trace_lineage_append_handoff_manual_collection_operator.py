"""Source-bound local manual evidence collection draft and return worksheet.

The collection scope is a distinct, explicit selection from the
original reviewed proposal roster. All upstream packages are
reproduced. No model question or private review reason is included in
the manual collection draft. This operator never dispatches anything.
"""
import argparse
from html import escape
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review_operator as reviewpackage
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection as collection
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-collection-package.v1'
PIN = 'advisory_manual_evidence_collection_package_sha256'
CONTEXT = 'private-manual-collection-draft.json'
HTML = 'private-manual-collection-draft.html'
RECEIPT = 'private-manual-collection-receipt.json'
MAX_HTML_BYTES = 4 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 8 * 1024 * 1024
LIMITS = {CONTEXT: collection.MAX_COLLECTION_BYTES, HTML: MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


@replay.unchanged_sources
def _material(args, reviewed_root, reviewed_pin, extras=()):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(reviewed_pin),
            'Exact complete original request review package bindings required')
    root = clientop._root(Path(reviewed_root), verify=True)
    files, receipt, summary, local, declared = reviewpackage._package(
        *args, extras=[root, *extras], include_originals=True)
    require(receipt[reviewpackage.PIN] == reviewed_pin, 'Original exact retained request review package changed')
    reconcileop._repeat(root, files, reviewpackage.LIMITS)
    values = (local, receipt['review_template_bytes_sha256'], declared,
              receipt['human_review_declaration_bytes_sha256'], summary, summary[review.PIN], reviewed_pin)
    return values, (root, files)


def _repeat(retained):
    reconcileop._repeat(retained[0], retained[1], reviewpackage.LIMITS)


def candidates_preview(args, reviewed_root, reviewed_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private local manual collection candidate inspection required')
    values, retained = _material(args, reviewed_root, reviewed_pin)
    summary = values[4]
    candidates = [{
        'request_reference': row['request_reference'], 'followup_reference': row['followup_reference'],
        'request_kind': row['request_kind'], 'referenced_evidence_aliases': row['referenced_evidence_aliases'],
        'reviewed_request_row_sha256': digest(row), 'new_manual_request_supplied': True,
        'collection_authorized': False,
    } for row in summary['requests'] if row['disposition'] == review.STATES[3]]
    result = {
        'request_review_sha256': summary[review.PIN], 'original_request_review_package_sha256': reviewed_pin,
        'original_proposed_request_count': summary['original_proposed_request_count'],
        'manual_collection_candidate_count': len(candidates),
        'candidates': candidates, 'explicit_selection_still_required': True,
        'collection_authorized': False, 'execution_authorized': False,
    }
    _repeat(retained)
    return result


def scope_preview(args, reviewed_root, reviewed_pin, selected, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private manual collection scope required')
    extras = [Path(target)] if target is not None else []
    values, retained = _material(args, reviewed_root, reviewed_pin, extras)
    result = collection.scope(*values, selected)
    _repeat(retained)
    return result


def scope_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact manual collection scope preview required')
    value = scope_preview(*args, confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact private manual collection scope changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, collection.MAX_SCOPE_BYTES)
    reviewop._repeat(Path(target), raw, collection.MAX_SCOPE_BYTES)
    return value


def _html(value):
    rows = collection._collection(value, value[collection.PIN])
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<meta name="referrer" content="no-referrer"><title>Private manual evidence collection draft</title>',
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}',
        'main{max-width:76rem;margin:auto}article{border:1px solid #87939d;padding:1rem;margin:1rem 0}',
        'h1,h2,h3{line-height:1.2}dt{font-weight:bold}dd{margin:0 0 .7rem}',
        '.notice,.request{border-left:4px solid #87939d;padding:.8rem;white-space:pre-wrap;overflow-wrap:anywhere}',
        'code{overflow-wrap:anywhere}</style></head><body><main><h1>Private manual evidence collection draft</h1>',
        '<p class="notice">Undispatched private draft. This package grants no access or distribution authority. '
        'Verify the appropriate company-controlled authorization, consent, recipient, purpose, and retention '
        'requirements separately before using any request. Do not copy unnecessary sensitive material.</p>',
        '<p>Original proposed requests: ', str(value['original']['original_proposed_request_count']),
        ' · Selected: ', str(len(rows)), ' · Omitted: ', str(value['omitted']['original_proposed_request_count']), '</p>',
    ]
    for row in rows:
        parts.extend(('<article><h2>', escape(row['collection_reference']), '</h2><dl><dt>Original proposal alias</dt><dd>',
                      escape(row['original_request_reference']), '</dd><dt>Original proposed evidence kind</dt><dd>',
                      escape(row['original_proposed_evidence_kind']), '</dd><dt>Original retained aliases</dt><dd>',
                      escape(', '.join(row['original_referenced_evidence_aliases'])), '</dd></dl>',
                      '<p><strong>New human-authored draft request</strong></p><p class="request">',
                      escape(row['human_authored_manual_request']), '</p></article>'))
    parts.extend(('<p>Return only separately authorized evidence. Record an explicit supplied-unverified, declined, '
                  'unavailable or not-supplied state for every selected item. Returned bytes do not establish '
                  'source authenticity, relevance, sufficiency, or a business outcome.</p>',
                  '<p>Exact collection digest: <code>', escape(value[collection.PIN]), '</code></p></main></body></html>'))
    raw = ''.join(parts).encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private collection draft exceeds byte budget')
    return raw


def _package(args, reviewed_root, reviewed_pin, scope_path, scope_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    scope_path = Path(scope_path)
    raw, spec = reviewop._read(scope_path, scope_pin, collection.MAX_SCOPE_BYTES)
    values, retained = _material(args, reviewed_root, reviewed_pin, [scope_path, *extras])
    value = collection.project(*values, spec, scope_pin)
    files = {CONTEXT: canonical(value), HTML: _html(value)}
    receipt = {
        'format': FORMAT, 'original_request_review_package_sha256': reviewed_pin,
        'request_review_sha256': value['request_review_sha256'], 'scope_bytes_sha256': scope_pin,
        'collection_sha256': value[collection.PIN],
        'original_proposed_request_count': value['original']['original_proposed_request_count'],
        'original_selected_collection_count': value['selected']['original_proposed_request_count'],
        'original_omitted_request_count': value['omitted']['original_proposed_request_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files), 'original_request_review_reproduced': True,
        'new_human_request_text_included_for_private_manual_collection_draft': True,
        'original_model_question_and_private_review_reason_not_copied': True,
        'separate_collection_authorization_required': True,
        **dict.fromkeys(collection.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    reviewop._repeat(scope_path, raw, collection.MAX_SCOPE_BYTES)
    _repeat(retained)
    return files, receipt, value


def package_preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private manual collection draft preview required')
    return _package(*args)[1]


def package_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact manual collection draft preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private manual collection draft changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _verified_collection(args, collection_root, collection_pin, extras=()):
    require(isinstance(args, (list, tuple)) and len(args) == 6 and matrix.pin(collection_pin),
            'Exact complete original collection package bindings required')
    root = clientop._root(Path(collection_root), verify=True)
    files, receipt, value = _package(*args, extras=[root, *extras])
    require(receipt[PIN] == collection_pin, 'Original exact manual collection package changed')
    reconcileop._repeat(root, files, LIMITS)
    return value, (root, files)


def template_preview(args, collection_root, collection_pin, *, confirmed=False, target=None):
    require(confirmed is True, 'Explicit private local return template required')
    extras = [Path(target)] if target is not None else []
    value, retained = _verified_collection(args, collection_root, collection_pin, extras)
    result = collection.return_template(value, value[collection.PIN], collection_pin)
    reconcileop._repeat(retained[0], retained[1], LIMITS)
    return result


def template_retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact return worksheet preview required')
    result = template_preview(*args, confirmed=True, target=target)
    require(digest(result) == expected, 'Original exact private return worksheet changed')
    raw = canonical(result)
    if not verify:
        operator._save(Path(target), raw, collection.MAX_RETURN_SPEC_BYTES)
    reviewop._repeat(Path(target), raw, collection.MAX_RETURN_SPEC_BYTES)
    return result


def _review_flags(p):
    reviewpackage._review_flags(p)
    p.add_argument('--reviewed-request-package', type=Path, required=True)
    p.add_argument('--reviewed-request-package-sha256', required=True)


def _review_arguments(a):
    return reviewpackage._review_arguments(a), a.reviewed_request_package, a.reviewed_request_package_sha256


def _collection_flags(p):
    _review_flags(p)
    p.add_argument('--manual-collection-scope', type=Path, required=True)
    p.add_argument('--manual-collection-scope-sha256', required=True)
    p.add_argument('--max-collection-bytes', type=int, required=True)


def _collection_arguments(a):
    return (*_review_arguments(a), a.manual_collection_scope, a.manual_collection_scope_sha256, a.max_collection_bytes)


def _template_flags(p):
    _collection_flags(p)
    p.add_argument('--manual-collection-package', type=Path, required=True)
    p.add_argument('--manual-collection-package-sha256', required=True)


def _template_arguments(a):
    return (_collection_arguments(a), a.manual_collection_package, a.manual_collection_package_sha256)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('candidates', 'scope-preview', 'scope-export', 'scope-verify',
                      'package-preview', 'package-export', 'package-verify',
                      'template-preview', 'template-export', 'template-verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        if operation.startswith('template-'):
            _template_flags(p)
        elif operation.startswith('package-'):
            _collection_flags(p)
        else:
            _review_flags(p)
        if operation.startswith('scope-'):
            p.add_argument('--request', action='append', required=True)
        if operation.endswith('-export') or operation.endswith('-verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.operation == 'candidates':
            result = candidates_preview(*_review_arguments(a), confirmed=True)
            field = digest(result)
        else:
            family, operation = a.operation.split('-')
            retention = ({'target': a.output, 'expected': a.expected_sha256, 'verify': operation == 'verify'}
                         if operation != 'preview' else {})
            if family == 'scope':
                args = (*_review_arguments(a), a.request)
                result = (scope_preview(*args, confirmed=True) if operation == 'preview'
                          else scope_retain(*args, confirmed=True, **retention))
                field = digest(result)
            elif family == 'package':
                args = _collection_arguments(a)
                result = (package_preview(*args, confirmed=True) if operation == 'preview'
                          else package_retain(*args, confirmed=True, **retention))
                field = result[PIN]
            else:
                args = _template_arguments(a)
                result = (template_preview(*args, confirmed=True) if operation == 'preview'
                          else template_retain(*args, confirmed=True, **retention))
                field = digest(result)
        print(canonical(result).decode('ascii') if a.show_private_json else field)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private manual collection refused; inspect exact reviewed requests, scope and collection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
