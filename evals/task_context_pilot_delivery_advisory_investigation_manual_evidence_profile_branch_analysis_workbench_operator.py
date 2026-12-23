"""Build a metadata-only offline handoff declaration authoring workbench.

The HTML never embeds candidate text or questions. The operator explicitly
selects the exact local candidate and verifies its receipt and file digest,
then chooses evidence references and authors a question. Any edits invalidate
the human review assertions. A resulting declaration is not disclosure
authority. The authoritative handoff operator reproduces the full chain.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_handoff_operator as handoff
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = handoff.PREFIX + '-workbench.v1'
PACKAGE = handoff.PREFIX + '-workbench-package.v1'
PIN = 'branch_followup_analysis_workbench_sha256'
HTML = 'private-analysis-declaration-workbench.html'
ORIGINAL_RECEIPT = 'private-original-mask-receipt.json'
RECEIPT = 'private-analysis-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + masking.MAX_RECEIPT_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, ORIGINAL_RECEIPT: masking.MAX_RECEIPT_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_material_analysis_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline analysis script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(receipt, candidate, script):
    payload = {
        'format': FORMAT,
        'receipt': receipt,
        'receipt_bytes_sha256': digest(receipt),
        'candidate_byte_count': len(candidate),
        'candidate_bytes_sha256': sha256(candidate).hexdigest(),
        'maximum_declaration_bytes': handoff.MAX_DECLARATION_BYTES,
        'candidate_text_embedded': False,
        'execution_authorized': False,
    }
    encoded = canonical(payload).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    script_hash = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    header = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'sha256-' + script_hash + '\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'; connect-src \'none\'; object-src \'none\'">'
        '<meta name="referrer" content="no-referrer">'
        '<title>Private OWG analysis declaration</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.55}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,textarea,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'textarea{width:100%;min-height:8rem}pre{white-space:pre-wrap;overflow-wrap:anywhere}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}'
        ':focus-visible{outline:3px solid #769cc9}</style></head><body><main>'
        '<h1>Private analysis declaration</h1>'
        '<p class="notice">Only the private receipt metadata is embedded. Select the exact local masked '
        'candidate and confirm permission to inspect it. Candidate text is untrusted, may still '
        'contain identifying information, and is never executed or sent. No disclosure permission '
        'is granted by this page or its downloaded declaration.</p>'
        '<p>Candidate excerpts: ' + str(receipt['candidate_excerpt_count']) +
        ' · Candidate text bytes: ' + str(receipt['output_text_byte_count']) + '</p>'
        '<label for="candidate-file">Exact retained private candidate JSON</label>'
        '<input id="candidate-file" type="file" accept=".json,application/json">'
        '<label><input id="confirm-local-read" type="checkbox"> I confirm permission to inspect this candidate locally</label>'
        '<button id="load" type="button" disabled>Verify and inspect local candidate</button>'
        '<button id="clear" type="button" disabled>Clear private candidate and question</button>'
        '<section id="rows" aria-label="Explicit candidate selection"></section>'
        '<p id="counts" aria-live="polite"></p>'
        '<h2>Human-authored question</h2>'
        '<label for="question">Question for separate analysis (maximum 4,000 UTF-8 bytes)</label>'
        '<textarea id="question" disabled spellcheck="false" autocomplete="off"></textarea>'
        '<h2>Explicit local review assertions</h2>'
        '<label><input id="confirm-review" type="checkbox" disabled> I have reviewed the exact candidate '
        'selection and question locally</label>'
        '<label><input id="confirm-policy" type="checkbox" disabled> I have separately checked the applicable '
        'disclosure policy</label>'
        '<p>These are human assertions only. The system does not authenticate the reviewer or establish '
        'that disclosure is permitted. Editing the question or selection clears both assertions.</p>'
        '<button id="download" type="button" disabled>Download private analysis declaration</button>'
        '<p id="status" role="status">Verifying the retained receipt locally.</p>'
        '<p>Last exported file SHA-256: <code id="digest"></code></p>'
        '<noscript>Use the authoritative Python declaration helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private analysis workbench HTML exceeds byte budget')
    return raw


def project(receipt, receipt_pin, files, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    rows = handoff._check_candidate(receipt, receipt_pin, files)
    candidate = files[masking.PACKET_FILE]
    script = _script()
    output = {HTML: _html(receipt, candidate, script),
              ORIGINAL_RECEIPT: canonical(receipt)}
    result = {
        'format': PACKAGE,
        'branch_followup_mask_package_sha256': receipt_pin,
        'original_mask_receipt_bytes_sha256': digest(receipt),
        'candidate_bytes_sha256': sha256(candidate).hexdigest(),
        'candidate_byte_count': len(candidate),
        'candidate_excerpt_count': len(rows),
        'candidate_text_byte_count': receipt['output_text_byte_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'candidate_text_embedded': False,
        'human_question_embedded': False,
        'all_candidates_initially_unselected': True,
        'explicit_local_file_selection_required': True,
        'explicit_review_assertions_required': True,
        'selection_or_question_edits_clear_review_assertions': True,
        'authoritative_local_handoff_validation_required': True,
        'external_distribution_authorized': False,
        'execution_authorized': False,
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    require(_script() == script, 'Fixed offline analysis script changed during export')
    return output, result


def _package(args, mask_root, receipt_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original retained mask bindings required')
    root = clientop._root(Path(mask_root), verify=True)
    files, receipt = masking._material(*args, extras=[root, *extras])
    require(receipt[masking.PIN] == receipt_pin, 'Original exact retained mask receipt changed')
    handoffop._write(root, files, masking.LIMITS, True)
    output, result = project(receipt, receipt_pin, files, maximum)
    handoffop._write(root, files, masking.LIMITS, True)
    return output, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local analysis authoring confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local analysis authoring and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact analysis authoring preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        masking._flags(p)
        p.add_argument('--retained-mask-package', type=Path, required=True)
        p.add_argument('--mask-package-sha256', required=True)
        p.add_argument('--max-analysis-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local-analysis-authoring', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (masking._arguments(a), a.retained_mask_package,
                a.mask_package_sha256, a.max_analysis_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private analysis authoring refused; inspect exact original candidate package.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
