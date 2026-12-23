"""Reproduce an exact private review ledger as a read-only offline dashboard.

The dashboard contains private metadata and no original source, claim,
quotation, surrounding-context or private reason text. It is not a public
artifact. The full original ledger is reproduced before export, and the
browser checks embedded metadata bytes before allowing local display.
Filtering and pagination are display-only and do not alter denominators.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = ledger.PREFIX + '-dashboard.v1'
PACKAGE = ledger.PREFIX + '-dashboard-package.v1'
PIN = 'branch_analysis_review_ledger_dashboard_sha256'
HTML = 'private-review-ledger-dashboard.html'
RECEIPT = 'private-review-ledger-dashboard-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 6 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_review_ledger_dashboard.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline review ledger dashboard script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, script):
    payload = {
        'format': FORMAT,
        'ledger': value,
        'ledger_bytes_sha256': digest(value),
        'private_metadata_embedded': True,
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
        '<title>Private OWG review ledger dashboard</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.2rem;line-height:1.5}'
        'main{max-width:96rem;margin:auto}h1,h2{line-height:1.2}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,button{font:inherit;padding:.45rem;max-width:100%;box-sizing:border-box}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        'dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(12rem,1fr));gap:.5rem 1rem}'
        'dt{font-weight:600;grid-column:auto}dd{margin:0 0 .5rem;overflow-wrap:anywhere}'
        '.table-scroll{overflow:auto;max-height:70vh;border:1px solid #87939d}'
        'table{border-collapse:collapse;min-width:100%;font-size:.92rem}'
        'th,td{text-align:left;vertical-align:top;padding:.45rem .65rem;border-bottom:1px solid #87939d}'
        'th{position:sticky;top:0;background:Canvas;color:CanvasText;z-index:1}'
        '[hidden]{display:none!important}:focus-visible{outline:3px solid #769cc9}'
        '</style></head><body><main>'
        '<h1>Private evidence and review ledger</h1>'
        '<p class="notice">This local HTML contains private metadata, including source and claim aliases '
        'and recorded disposition counts. It contains no claim, quotation, surrounding source context '
        'or private reason text. Do not distribute without separate authorization. The display checks '
        'embedded bytes, not source truth or semantic support. It is read-only and cannot approve, '
        'prioritize or execute follow-up actions.</p>'
        '<label><input id="confirm-display" type="checkbox"> I confirm permission to display the local private metadata</label>'
        '<button id="show" type="button" disabled>Show private ledger</button>'
        '<button id="hide" type="button" disabled>Hide private ledger</button>'
        '<p id="status" role="status">Checking exact embedded private metadata.</p>'
        '<section id="panel" hidden><h2>Global original denominators</h2>'
        '<p>Not supplied means that the corresponding independently retained review artifact was not '
        'included in this ledger. It does not mean zero, explicitly unreviewed, or completed.</p>'
        '<dl id="totals"></dl>'
        '<h2>Explore exact metadata</h2>'
        '<label for="family">Row population</label><select id="family"></select>'
        '<label for="query">Filter displayed aliases, states and counts</label>'
        '<input id="query" type="text" maxlength="120" autocomplete="off" spellcheck="false">'
        '<label for="page-size">Rows per page</label><select id="page-size">'
        '<option value="20">20</option><option value="50">50</option><option value="100">100</option></select>'
        '<button id="reset" type="button">Clear filter</button>'
        '<p id="caption" aria-live="polite"></p>'
        '<div class="table-scroll" tabindex="0" role="region" aria-label="Private review ledger table">'
        '<table id="table" aria-describedby="caption"></table></div>'
        '<button id="previous" type="button" disabled>Previous page</button>'
        '<button id="next" type="button" disabled>Next page</button>'
        '<p>Counts describe supplied artifacts only. Distinct quoted bytes are interval unions, not '
        'semantic coverage. Cross-tab rows count selected context occurrences, not independent '
        'claims or agreement. Filtering changes visible rows only.</p></section>'
        '<noscript>Use the exact retained JSON ledger and authoritative metadata pages if JavaScript '
        'is unavailable.</noscript></main>'
    )
    raw = (header + '<script type="application/json" id="dashboard-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private review ledger dashboard exceeds byte budget')
    return raw


def project(value, expected, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    ledger._check(value, expected, ledger.PIN, ledger.FORMAT)
    require(value['mode'] in ledger.MODES
            and value['private_claim_quote_context_and_reason_text_excluded'] is True
            and value['null_optional_counts_mean_artifact_not_supplied'] is True
            and value['only_descriptive_deterministic_counts_and_recorded_dispositions'] is True,
            'Exact metadata-only private ledger required')
    script = _script()
    files = {HTML: _html(value, script)}
    result = {
        'format': PACKAGE,
        'branch_analysis_review_ledger_sha256': expected,
        'branch_analysis_quote_provenance_sha256': value['branch_analysis_quote_provenance_sha256'],
        'branch_followup_analysis_return_sha256': value['branch_followup_analysis_return_sha256'],
        'ledger_bytes_sha256': digest(value),
        'mode': value['mode'],
        'available_families': [family for family in ledger.FAMILIES if value[family] is not None],
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'inspection_selected_occurrence_count': value['inspection_selected_occurrence_count'],
        'context_count': value['context_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(files),
        'private_metadata_embedded': True,
        'claim_quote_context_and_reason_text_embedded': False,
        'explicit_local_metadata_display_confirmation_required': True,
        'filters_do_not_change_original_denominators': True,
        'browser_embedded_byte_check_not_authoritative_source_replay': True,
        'read_only_dashboard': True,
        'execution_authorized': False,
        'external_distribution_authorized': False,
        'semantic_support_verified': False,
        'source_truth_verified': False,
    }
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline review ledger dashboard script changed during export')
    return files, result


def _package(mode, provenance_args, report_path, report_pin, ledger_path, ledger_pin, maximum,
             *, claim=None, selection=None, contexts=None, extras=()):
    ledger_path = review._path(ledger_path)
    require(matrix.pin(ledger_pin), 'Independent exact retained ledger digest required')
    value = ledger.preview(mode, provenance_args, report_path, report_pin, claim=claim,
                           selection=selection, contexts=contexts, confirmed=True,
                           extras=[ledger_path, *extras])
    require(value[ledger.PIN] == ledger_pin, 'Original exact retained review ledger changed')
    raw = canonical(value)
    reviewop._repeat(ledger_path, raw, ledger.MAX_BYTES)
    output, receipt = project(value, ledger_pin, maximum)
    reviewop._repeat(ledger_path, raw, ledger.MAX_BYTES)
    return output, receipt


def preview(*args, confirmed=False, **kwargs):
    require(confirmed is True, 'Explicit local private dashboard confirmation required')
    return _package(*args, **kwargs)[1]


def retain(*args, target, expected, verify=False, confirmed=False, **kwargs):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local dashboard retention and independent preview digest required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, **kwargs, extras=[root])
    require(result[PIN] == expected, 'Original exact private dashboard preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def _flags(p, mode):
    ledger._flags(p, mode)
    p.add_argument('--retained-review-ledger', type=Path, required=True)
    p.add_argument('--review-ledger-sha256', required=True)
    p.add_argument('--max-review-ledger-dashboard-bytes', type=int, required=True)
    p.add_argument('--confirm-local-review-ledger-dashboard', action='store_true', required=True)


def _baseline_flags(p):
    _flags(p, 'baseline')


def _claims_flags(p):
    _flags(p, 'claims')


def _selection_flags(p):
    _flags(p, 'selection')


def _claim_selection_flags(p):
    _flags(p, 'claim-selection')


def _contexts_flags(p):
    _flags(p, 'contexts')


def _combined_flags(p):
    _flags(p, 'combined')


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for mode in ledger.MODES:
        for operation in ('preview', 'export', 'verify'):
            p = sub.add_parser(mode + '-' + operation, allow_abbrev=False)
            _flags(p, mode)
            if operation != 'preview':
                p.add_argument('--output', type=Path, required=True)
                p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    mode, operation = a.operation.rsplit('-', 1)
    try:
        args, kwargs = ledger._arguments(a, mode)
        args = (*args, a.retained_review_ledger, a.review_ledger_sha256,
                a.max_review_ledger_dashboard_bytes)
        value = (preview(*args, **kwargs, confirmed=True) if operation == 'preview'
                 else retain(*args, **kwargs, target=a.output, expected=a.expected_sha256,
                             verify=operation == 'verify', confirmed=True))
        print(canonical(value).decode('ascii') if a.show_private_json else value[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review ledger dashboard refused; inspect exact retained ledger bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
