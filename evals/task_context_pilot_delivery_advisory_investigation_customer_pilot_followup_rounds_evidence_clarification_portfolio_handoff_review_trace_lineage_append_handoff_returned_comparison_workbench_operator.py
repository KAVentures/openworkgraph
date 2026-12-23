"""Offline returned-analysis review choices authoring.

The workbench is a separately retained package, preserving the original
inspection bytes. It contains a fixed local script, blank identities
and a byte-exact copy of the scoped original static inspection page.
The browser authors choices, not a declaration, approval or operation.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator as comparisonop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

DATA_FORMAT = 'openworkgraph.delivery-advisory-returned-comparison-review-workbench.v1'
FORMAT = 'openworkgraph.delivery-advisory-returned-comparison-review-workbench-package.v1'
PIN = 'advisory_returned_comparison_review_workbench_package_sha256'
HTML = 'private-returned-comparison-review-workbench.html'
INSPECTION = comparisonop.HTML
WORKSHEET = comparisonop.WORKSHEET
RECEIPT = 'private-returned-comparison-review-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 20 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, INSPECTION: comparisonop.MAX_HTML_BYTES,
          WORKSHEET: review.MAX_TEMPLATE_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_returned_comparison_review_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline comparison review script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _data(local, inspection_pin, original_receipt):
    blank = review.template(*local)
    require(matrix.pin(inspection_pin) and original_receipt[comparisonop.INSPECTION_PIN] == inspection_pin
            and original_receipt['review_template_bytes_sha256'] == digest(blank)
            and original_receipt['selected_claim_occurrence_count'] == len(blank['claims'])
            and original_receipt['selected_question_count'] == blank['selected_question_count'],
            'Exact retained inspection and blank worksheet required')
    return {
        'format': DATA_FORMAT, 'inspection_package_sha256': inspection_pin,
        'template_bytes_sha256': digest(blank), 'template': blank,
        'maximum_choices_bytes': review.MAX_DECLARATION_BYTES,
        'claim_text_included': False, 'execution_authorized': False,
    }


def _html(data, script):
    payload = canonical(data).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    script_hash = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    header = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'sha256-' + script_hash + '\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'; connect-src \'none\'; object-src \'none\'">'
        '<meta name="referrer" content="no-referrer"><title>Private returned comparison dispositions</title>'
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}'
        'main{max-width:70rem;margin:auto}article{border:1px solid #87939d;padding:.8rem;margin:.7rem 0}'
        'article p,code{overflow-wrap:anywhere}label{display:block;font-weight:600}'
        'input,select,button{font:inherit;padding:.3rem;max-width:100%}input,select{display:block;width:95%;margin:.3rem 0}'
        'button{margin:.3rem;padding:.4rem .8rem}:focus-visible{outline:3px solid #769cc9}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}</style></head><body><main>'
        '<h1>Private returned comparison dispositions</h1>'
        '<p class="notice">This page does not choose, approve or execute any claim. Every selected occurrence '
        'needs its own explicit human disposition. Exact quote bytes and repeated claims are not proof of '
        'truth or corroboration. Keep the review and its downloaded files in your authorized private environment.</p>'
        '<p><a href="' + INSPECTION + '" target="_blank" rel="noopener noreferrer">'
        'Open the exact original scoped inspection in another tab</a>. '
        'Match each claim reference to the original question, model output and quote in that inspection. '
        'This authoring page contains only claim identities; original model text is not copied into its script data.</p>'
        '<p>Selected questions: ' + str(data['template']['selected_question_count']) + ' / ' +
        str(data['template']['original_question_count']) + ' · Selected claim occurrences: ' +
        str(data['template']['selected_claim_occurrence_count']) + ' / ' +
        str(data['template']['original_claim_occurrence_count']) + '</p>'
        '<p>All rows begin unresolved. Unreviewed requires no reason. Other states require a private reason. '
        'A candidate for separate evaluation is not approved knowledge. Do not copy unnecessary sensitive material.</p>'
        '<section id="claims" aria-label="Explicit claim occurrence dispositions"></section>'
        '<h2>Save private choices</h2>'
        '<p>Download final choices only after every selected occurrence has an explicit disposition. '
        'An incomplete checkpoint is a distinct format and cannot be submitted as final choices. '
        'Record the SHA-256 separately. The existing declaration operator must independently revalidate the choices.</p>'
        '<button type="button" id="final" disabled>Download final private choices</button>'
        '<button type="button" id="checkpoint">Download private checkpoint</button>'
        '<button type="button" id="copy" disabled>Copy SHA-256 only</button><p><code id="digest"></code></p>'
        '<h2>Restore a private file</h2><label>Choose local choices or checkpoint file'
        '<input type="file" id="restore-file" accept=".json,application/json"></label>'
        '<label>Independently recorded SHA-256<input type="text" id="restore-pin" maxlength="64" autocomplete="off"></label>'
        '<button type="button" id="restore">Verify and restore</button>'
        '<p id="status" role="status">JavaScript required for local authoring.</p><ul id="issues" aria-live="polite"></ul>'
        '<noscript>Use the existing Python choices helper if JavaScript is unavailable.</noscript></main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + payload +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private returned comparison workbench exceeds byte budget')
    return raw


def _package(args, inspection_root, inspection_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    local, retained = comparisonop._verified_inspection(args, inspection_root, inspection_pin, extras)
    root, original, original_receipt = retained
    data = _data(local, inspection_pin, original_receipt)
    script = _script()
    files = {HTML: _html(data, script), INSPECTION: original[comparisonop.HTML],
             WORKSHEET: original[comparisonop.WORKSHEET]}
    require(files[WORKSHEET] == canonical(data['template']), 'Original exact blank worksheet bytes changed')
    receipt = {
        'format': FORMAT, 'original_inspection_package_sha256': inspection_pin,
        'review_template_bytes_sha256': data['template_bytes_sha256'],
        'comparison_sha256': data['template']['comparison_sha256'],
        'scope_bytes_sha256': data['template']['scope_bytes_sha256'],
        'selected_question_count': data['template']['selected_question_count'],
        'selected_claim_occurrence_count': data['template']['selected_claim_occurrence_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'original_static_inspection_bytes_sha256': sha256(files[INSPECTION]).hexdigest(),
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_inspection_reproduced': True, 'original_static_inspection_retained_byte_exact': True,
        'original_blank_worksheet_retained_byte_exact': True,
        'authoring_page_contains_no_original_model_or_quote_text': True,
        'explicit_local_choices_download_required': True, 'checkpoint_is_not_final_choices': True,
        'authoritative_local_declaration_validation_required': True,
        'human_dispositions_inferred': False, 'human_identity_authenticated': False,
        'candidate_is_approved_knowledge': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline review script changed during export')
    reconcileop._repeat(root, original, comparisonop.INSPECTION_LIMITS)
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local review workbench preview required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact review workbench preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private review workbench preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def _binding_flags(p):
    comparisonop._inspection_flags(p)
    p.add_argument('--returned-comparison-inspection', type=Path, required=True)
    p.add_argument('--returned-comparison-inspection-sha256', required=True)
    p.add_argument('--max-review-workbench-bytes', type=int, required=True)


def _binding_arguments(a):
    return (comparisonop._inspection_arguments(a), a.returned_comparison_inspection,
            a.returned_comparison_inspection_sha256, a.max_review_workbench_bytes)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        _binding_flags(p)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = _binding_arguments(a)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private returned comparison workbench refused; inspect exact original inspection bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
