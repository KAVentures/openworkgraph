"""Build a self-contained offline branch difference review workbench.

The retained exact scope is reproduced from the original profile tree.
The workbench authors choices or a separate incomplete checkpoint. It
does not read source artifacts, alter profiles, or authorize execution.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = review.PREFIX + '-workbench.v1'
PACKAGE = review.PREFIX + '-workbench-package.v1'
PIN = 'branch_review_workbench_package_sha256'
HTML = 'private-branch-review-workbench.html'
SCOPE = 'private-branch-review-scope.json'
RECEIPT = 'private-branch-review-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 3 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 6 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, SCOPE: review.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_branch_review_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline review script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(scope, scope_bytes_pin, script):
    payload = {
        'format': FORMAT, 'scope': scope, 'scope_bytes_sha256': scope_bytes_pin,
        'maximum_choices_bytes': review.MAX_BYTES, 'execution_authorized': False,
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
        '<title>Private OWG branch difference review</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.55}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem;overflow-wrap:anywhere}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,textarea,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'textarea{width:100%}button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        ':focus-visible{outline:3px solid #769cc9}.notice{border-left:4px solid #87939d;padding:.8rem}'
        '</style></head><body><main><h1>Private branch difference review</h1>'
        '<p class="notice">Each selected difference is an observation about exact binding identity or '
        'absence, not a judgment about source truth. Nothing here changes a profile or authorizes '
        'an operation. Keep the scope, choices and checkpoint files private.</p>'
        '<p>Selected differences: ' + str(scope['selected_difference_row_count']) +
        ' of ' + str(scope['original_difference_row_count']) + '. Omitted: ' +
        str(scope['omitted_difference_row_count']) + '.</p>'
        '<p>Exact binding values, underlying source paths and original artifacts are not included. '
        'Every selected row starts without a disposition; no choice is inferred.</p>'
        '<section id="review-rows" aria-label="Selected exact branch differences"></section>'
        '<h2>Save private choices</h2><p>Final choices require every disposition explicitly. '
        'Unreviewed means explicitly unreviewed, not omitted. A checkpoint is a distinct format '
        'for incomplete drafts and cannot be submitted as final choices.</p>'
        '<button type="button" id="download-final" disabled>Download final choices</button>'
        '<button type="button" id="download-checkpoint" disabled>Download private checkpoint</button>'
        '<h2>Restore exact private input</h2>'
        '<label for="restore-file">Private choices or checkpoint file</label>'
        '<input type="file" id="restore-file" accept=".json,application/json">'
        '<label for="restore-pin">Independently recorded file SHA-256</label>'
        '<input type="text" id="restore-pin" autocomplete="off" spellcheck="false" maxlength="64">'
        '<label><input type="checkbox" id="confirm-replacement"> Replace current unsaved choices</label>'
        '<button type="button" id="restore" disabled>Verify and restore</button>'
        '<p id="status" role="status">Verifying the retained scope locally.</p>'
        '<p>Last exported file SHA-256: <code id="digest"></code></p>'
        '<noscript>Use the authoritative Python choices helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private review HTML exceeds byte budget')
    return raw


def project(scope, scope_bytes_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    require(matrix.pin(scope_bytes_pin) and digest(scope) == scope_bytes_pin,
            'Independent exact retained scope byte digest required')
    review._check(scope, scope[review.SCOPE_PIN], review.SCOPE_PIN, review.SCOPE)
    script = _script()
    files = {HTML: _html(scope, scope_bytes_pin, script), SCOPE: canonical(scope)}
    receipt = {
        'format': PACKAGE,
        'branch_comparison_sha256': scope['branch_comparison_sha256'],
        'scope_bytes_sha256': scope_bytes_pin,
        'branch_review_scope_sha256': scope[review.SCOPE_PIN],
        'original_difference_row_count': scope['original_difference_row_count'],
        'selected_difference_row_count': scope['selected_difference_row_count'],
        'omitted_difference_row_count': scope['omitted_difference_row_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'all_choices_initially_unresolved': True,
        'checkpoint_distinct_from_final_choices': True,
        'authoritative_local_review_validation_required': True,
        'source_values_included': False,
        'private_reasons_included': False,
        'execution_authorized': False,
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline script changed during export')
    return files, receipt


def _package(args, comparison_path, comparison_pin, scope_path, scope_pin, maximum, extras=()):
    scope_path = review._path(scope_path)
    raw, retained = review._read(scope_path, scope_pin)
    exact = review._base(args, comparison_path, comparison_pin, [scope_path, *extras])
    roster = review.roster(exact, comparison_pin)
    scope = review.scope(roster, roster[review.ROSTER_PIN], retained['selected_references'])
    require(scope == retained, 'Original exact selected difference scope changed')
    files, receipt = project(scope, scope_pin, maximum)
    reviewop._repeat(scope_path, raw, review.MAX_BYTES)
    reviewop._repeat(review._path(comparison_path), canonical(exact), comparison.MAX_BYTES)
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local workbench preview required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private workbench preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact workbench preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        review._flags(p)
        p.add_argument('--scope', type=Path, required=True)
        p.add_argument('--scope-bytes-sha256', required=True)
        p.add_argument('--max-workbench-bytes', type=int, required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    args = (*review._arguments(a, 'roster'), a.scope, a.scope_bytes_sha256, a.max_workbench_bytes)
    try:
        receipt = (preview(*args, confirmed=True) if a.operation == 'preview'
                   else retain(*args, target=a.output, expected=a.expected_sha256,
                               verify=a.operation == 'verify', confirmed=True))
        print(canonical(receipt).decode('ascii') if a.show_private_json else receipt[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private branch review workbench refused; inspect exact comparison and retained scope.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
