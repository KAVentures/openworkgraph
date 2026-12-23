"""Exact private read-only ledger comparison dashboard.

The dashboard is a metadata-only local file. It reproduces every
retained ledger and the comparison before export. The fixed browser
script verifies the embedded report digests and row structure, then
renders supplied snapshot pairs; it cannot edit, authorize, prioritize
or transmit anything. Hiding the display does not erase the file.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_operator as comparison
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = comparison.PREFIX + '-dashboard.v1'
PACKAGE = comparison.PREFIX + '-dashboard-package.v1'
PIN = 'branch_analysis_review_ledger_comparison_dashboard_sha256'
HTML = 'private-review-ledger-comparison-dashboard.html'
RECEIPT = 'private-review-ledger-comparison-dashboard-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = comparison.MAX_BYTES + 512 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_review_ledger_comparison_dashboard.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed private comparison dashboard script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, script):
    payload = {'format': FORMAT, 'report': value, 'report_bytes_sha256': digest(value),
               'private_metadata_embedded': True, 'execution_authorized': False}
    encoded = canonical(payload).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    script_hash = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    header = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'sha256-' + script_hash + '\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'; connect-src \'none\'; object-src \'none\'">'
        '<meta name="referrer" content="no-referrer">'
        '<title>Private OWG ledger comparison</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.2rem;line-height:1.5}'
        'main{max-width:96rem;margin:auto}h1,h2{line-height:1.2}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,button{font:inherit;padding:.45rem;max-width:100%;box-sizing:border-box}'
        'button{margin:.4rem;padding:.45rem .8rem}dl{display:grid;grid-template-columns:'
        'minmax(12rem,2fr) minmax(4rem,1fr);gap:.5rem 1rem}'
        'dt{font-weight:600}dd{margin:0;overflow-wrap:anywhere}'
        '.table-scroll{overflow:auto;max-height:70vh;border:1px solid #87939d}'
        'table{border-collapse:collapse;min-width:100%;font-size:.92rem}'
        'th,td{text-align:left;vertical-align:top;padding:.45rem .65rem;border-bottom:1px solid #87939d}'
        'th{position:sticky;top:0;background:Canvas;color:CanvasText;z-index:1}'
        '[hidden]{display:none!important}:focus-visible{outline:3px solid #769cc9}'
        '</style></head><body><main>'
        '<h1>Private evidence and review snapshot comparison</h1>'
        '<p class="notice">This local HTML contains private comparison metadata, not source text, claim '
        'statements, quotations, context text or private reasons. Do not distribute it without separate '
        'authorization. Supplied order is not chronology. A matching disposition label is not '
        'reviewer agreement, semantic verification, or evidence that two distinct context packets '
        'contain identical context. A numeric difference is not measured progress.</p>'
        '<label><input id="confirm-display" type="checkbox"> I confirm permission to display the local private comparison metadata</label>'
        '<button id="show" type="button" disabled>Show private comparison</button>'
        '<button id="hide" type="button" disabled>Hide private comparison</button>'
        '<p id="status" role="status">Checking exact embedded private metadata.</p>'
        '<section id="panel" hidden><h2>Global original denominators</h2><dl id="totals"></dl>'
        '<h2>Supplied snapshot pair</h2><label for="pair">Compare two supplied snapshots</label>'
        '<select id="pair"></select><dl id="pair-totals"></dl>'
        '<p>Not supplied is distinct from explicitly unreviewed and explicitly not selected. '
        'Unretained occurrences have no invented labels. Right-minus-left is a descriptive difference '
        'in supplied order, not a directional conclusion.</p>'
        '<h2>Explore exact original populations</h2>'
        '<label for="family">Row population</label><select id="family">'
        '<option value="claims">Claims</option><option value="citations">Citations</option>'
        '<option value="occurrences">Retained occurrences</option><option value="evidence">Portable evidence</option>'
        '<option value="sources">Retained source artifacts</option><option value="artifact_identity_groups">Artifact identity groups (all snapshots)</option>'
        '<option value="pair_source_coverage">Exact pair source byte overlap</option>'
        '<option value="pair_candidate_coverage">Exact pair candidate byte overlap</option>'
        '</select><label for="query">Filter displayed aliases, labels and counts</label>'
        '<input id="query" type="text" maxlength="120" autocomplete="off" spellcheck="false">'
        '<label for="page-size">Rows per page</label><select id="page-size">'
        '<option value="20">20</option><option value="50">50</option><option value="100">100</option></select>'
        '<button id="reset" type="button">Clear filter</button>'
        '<p id="caption" aria-live="polite"></p>'
        '<div class="table-scroll" tabindex="0" role="region" aria-label="Private comparison table">'
        '<table id="table" aria-describedby="caption"></table></div>'
        '<button id="previous" type="button" disabled>Previous page</button>'
        '<button id="next" type="button" disabled>Next page</button>'
        '<p>The dashboard checks embedded bytes. Authoritative source replay remains separate. '
        'The file is read-only and contains no execution or review controls.</p></section>'
        '<noscript>Use the exact retained JSON comparison and authoritative metadata pages if '
        'JavaScript is unavailable.</noscript></main>'
    )
    raw = (header + '<script type="application/json" id="dashboard-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private comparison dashboard exceeds byte budget')
    return raw


def project(value, expected, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    comparison._check(value, expected, comparison.PIN, comparison.FORMAT)
    require(value['private_claim_quote_context_reason_and_path_text_excluded'] is True
            and value['supplied_order_is_not_chronology'] is True
            and value['comparison_requires_authoritative_source_replay'] is True,
            'Exact metadata-only private comparison required')
    script = _script()
    files = {HTML: _html(value, script)}
    result = {
        'format': PACKAGE,
        'branch_analysis_review_ledger_comparison_sha256': expected,
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'private_ledger_comparison_index_sha256': value['private_ledger_comparison_index_sha256'],
        'comparison_bytes_sha256': digest(value),
        'snapshot_count': value['snapshot_count'], 'pair_count': value['pair_count'],
        'claim_count': value['claim_count'], 'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum, 'files': handoffop._manifest(files),
        'private_metadata_embedded': True,
        'claim_quote_context_reason_and_path_text_embedded': False,
        'explicit_local_metadata_display_confirmation_required': True,
        'filters_do_not_change_original_denominators': True,
        'browser_embedded_byte_check_not_authoritative_source_replay': True,
        'read_only_dashboard': True, 'execution_authorized': False,
        'external_distribution_authorized': False, 'reviewer_consensus_inferred': False,
        'chronological_order_verified': False, 'review_progress_inferred': False,
    }
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed private comparison script changed during export')
    return files, result


def _package(args, retained_path, retained_pin, maximum, *, confirmations, extras=()):
    retained_path = review._path(retained_path)
    require(matrix.pin(retained_pin), 'Independent exact retained comparison digest required')
    result = comparison.preview(*args, confirmed=True, confirmations=confirmations,
                                extras=[retained_path, *extras])
    require(result[comparison.PIN] == retained_pin, 'Original exact retained comparison changed')
    raw = canonical(result)
    reviewop._repeat(retained_path, raw, comparison.MAX_BYTES)
    files, receipt = project(result, retained_pin, maximum)
    reviewop._repeat(retained_path, raw, comparison.MAX_BYTES)
    return files, receipt


def preview(*args, confirmed=False, confirmations=()):
    require(confirmed is True, 'Explicit local comparison dashboard confirmation required')
    return _package(*args, confirmations=confirmations)[1]


def retain(*args, target, expected, verify=False, confirmed=False, confirmations=()):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local comparison dashboard retention and independent preview digest required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, confirmations=confirmations, extras=[root])
    require(result[PIN] == expected, 'Original exact comparison dashboard preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        comparison._flags(p)
        p.add_argument('--retained-ledger-comparison', type=Path, required=True)
        p.add_argument('--ledger-comparison-sha256', required=True)
        p.add_argument('--max-ledger-comparison-dashboard-bytes', type=int, required=True)
        p.add_argument('--confirm-local-ledger-comparison-dashboard', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, controls = comparison._arguments(a)
        args = (args, a.retained_ledger_comparison, a.ledger_comparison_sha256,
                a.max_ledger_comparison_dashboard_bytes)
        value = (preview(*args, confirmed=True, confirmations=controls) if a.operation == 'preview'
                 else retain(*args, target=a.output, expected=a.expected_sha256,
                             verify=a.operation == 'verify', confirmed=True, confirmations=controls))
        print(canonical(value).decode('ascii') if a.show_private_json else value[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private comparison dashboard refused; inspect exact retained comparison inputs.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
