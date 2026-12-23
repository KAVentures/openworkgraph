"""Build a metadata-only offline quote inspection selection workbench.

The original normalized analysis is never embedded in the HTML. The
operator explicitly selects the exact retained normalized response and
confirms local access permission before any claim or quote is shown.
Only retained occurrence choices are exported. No original source
artifact is opened in the browser, and selection is not approval.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_provenance_operator as provenance
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_inspection_operator as inspection
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_return_operator as returned
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_analysis_review_operator as human_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = inspection.PREFIX + '-workbench.v1'
PACKAGE = inspection.PREFIX + '-workbench-package.v1'
PIN = 'branch_quote_inspection_workbench_sha256'
HTML = 'private-quote-inspection-workbench.html'
ROSTER_FILE = 'private-quote-inspection-roster.json'
RECEIPT = 'private-quote-inspection-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 6 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + inspection.MAX_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, ROSTER_FILE: inspection.MAX_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_quote_inspection_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline quote inspection script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, response_receipt, script):
    payload = {
        'format': FORMAT,
        'roster': value,
        'roster_bytes_sha256': digest(value),
        'normalized_response_bytes_sha256': response_receipt['normalized_response_bytes_sha256'],
        'normalized_response_byte_count': response_receipt['normalized_response_byte_count'],
        'original_response_bytes_sha256': response_receipt['original_response_bytes_sha256'],
        'maximum_choices_bytes': inspection.MAX_CHOICES_BYTES,
        'claim_text_embedded': False,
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
        '<title>Private OWG quote occurrence inspection</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.5}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'pre{white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #87939d;padding:.8rem}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}'
        ':focus-visible{outline:3px solid #769cc9}</style></head><body><main>'
        '<h1>Private quote occurrence inspection</h1>'
        '<p class="notice">Only private provenance metadata is embedded. Explicitly select the exact '
        'retained normalized response and confirm permission to inspect it. Returned claim and quote '
        'text are untrusted. No original source artifact is read by this page. Copied and inserted '
        'marker bytes are distinguished; neither a literal match nor a selected occurrence proves '
        'semantic support, truth, model intention, or authorization.</p>'
        '<p>Citations: ' + str(value['citation_count']) +
        ' · Literal occurrences: ' + str(value['literal_occurrence_count']) +
        ' · Retained occurrences: ' + str(value['retained_occurrence_count']) +
        ' · Unretained occurrences: ' + str(value['unretained_occurrence_count']) + '</p>'
        '<label for="response-file">Exact retained normalized private response JSON</label>'
        '<input id="response-file" type="file" accept=".json,application/json">'
        '<label><input id="confirm-local-read" type="checkbox"> I confirm permission to inspect the local response</label>'
        '<button id="load" type="button" disabled>Verify and inspect exact response</button>'
        '<button id="clear" type="button" disabled>Clear private response and choices</button>'
        '<section id="rows" aria-label="Explicit quote occurrence choices"></section>'
        '<p id="counts" aria-live="polite"></p>'
        '<h2>Save private choices</h2><p>Every citation initially has no selection state. '
        'Select retained occurrences explicitly or record no selection. Even a unique literal '
        'match is not preselected. Checkpoints may contain unresolved citations and are not '
        'accepted as final choices by the authoritative Python operator.</p>'
        '<button id="download-final" type="button" disabled>Download final inspection choices</button>'
        '<button id="download-checkpoint" type="button" disabled>Download private checkpoint</button>'
        '<h2>Restore exact private choices</h2>'
        '<label for="restore-file">Private choices or checkpoint file</label>'
        '<input id="restore-file" type="file" accept=".json,application/json">'
        '<label for="restore-pin">Independently recorded file SHA-256</label>'
        '<input id="restore-pin" type="text" autocomplete="off" spellcheck="false" maxlength="64">'
        '<label><input id="confirm-replacement" type="checkbox"> Replace current unsaved choices</label>'
        '<button id="restore" type="button" disabled>Verify and restore</button>'
        '<p id="status" role="status">Verifying the retained roster locally.</p>'
        '<p>Last exported file SHA-256: <code id="digest"></code></p>'
        '<noscript>Use the authoritative Python choices helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private quote inspection workbench HTML exceeds byte budget')
    return raw


def project(report, report_pin, response_snapshot, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    files, response_receipt, response_pin = provenance._parts(response_snapshot)
    normalized = human_review._normalized(response_receipt, response_pin, files)
    require(report['branch_followup_analysis_return_sha256'] == response_pin
            and report['portable_request_bytes_sha256'] == response_receipt['portable_request_bytes_sha256']
            and report['original_response_bytes_sha256'] == response_receipt['original_response_bytes_sha256'],
            'Exact private report and normalized response lineage required')
    value = inspection.roster(report, report_pin)
    claims = normalized['claims']
    citations = [(claim['claim_reference'], citation) for claim in claims
                 for citation in claim['citations']]
    require(len(claims) == value['claim_count'] and len(citations) == value['citation_count'],
            'Exact normalized claim and citation populations required')
    for row, (claim_ref, citation) in zip(value['rows'], citations):
        require(row['claim_reference'] == claim_ref
                and row['portable_reference'] == citation['reference']
                and citation['exact_quote_present_in_candidate'] is True
                and citation['semantic_support_verified'] is False
                and all(o['candidate_end_byte_exclusive'] - o['candidate_start_byte']
                        == len(citation['quote'].encode('utf-8')) for o in row['occurrences']),
                'Exact retained quotation occurrence identity required')
    script = _script()
    output = {HTML: _html(value, response_receipt, script),
              ROSTER_FILE: canonical(value)}
    result = {
        'format': PACKAGE,
        'branch_analysis_quote_provenance_sha256': report_pin,
        'branch_quote_inspection_roster_sha256': value[inspection.ROSTER_PIN],
        'branch_followup_analysis_return_sha256': response_pin,
        'normalized_response_bytes_sha256': response_receipt['normalized_response_bytes_sha256'],
        'normalized_response_byte_count': response_receipt['normalized_response_byte_count'],
        'claim_count': value['claim_count'],
        'citation_count': value['citation_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'claim_text_embedded': False,
        'quote_text_embedded': False,
        'source_artifact_text_embedded': False,
        'explicit_local_normalized_response_selection_required': True,
        'explicit_permission_confirmation_required': True,
        'every_occurrence_initially_unselected': True,
        'checkpoint_distinct_from_final_choices': True,
        'authoritative_local_inspection_validation_required': True,
        'model_intended_occurrence_inferred': False,
        'citation_semantic_support_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    require(_script() == script, 'Fixed offline quote inspection script changed during export')
    return output, result


def _package(args, report_path, report_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 4,
            'Complete original retained quote provenance bindings required')
    report, path, raw = inspection._material(args, report_path, report_pin, extras=extras)
    return_root, return_pin = args[1:3]
    root, snapshot = provenance._snapshot(return_root, returned.LIMITS, returned.RECEIPT, return_pin)
    output, result = project(report, report_pin, snapshot, maximum)
    handoffop._write(root, snapshot[0], returned.LIMITS, True)
    reviewop._repeat(path, raw, provenance.MAX_BYTES)
    return output, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local quote inspection authoring confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local quote inspection authoring and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact quote inspection authoring preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        provenance._flags(p)
        p.add_argument('--retained-quote-provenance', type=Path, required=True)
        p.add_argument('--quote-provenance-sha256', required=True)
        p.add_argument('--max-quote-inspection-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local-quote-inspection-authoring', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (provenance._arguments(a), a.retained_quote_provenance,
                a.quote_provenance_sha256, a.max_quote_inspection_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private quote inspection authoring refused; inspect exact provenance and retained response.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
