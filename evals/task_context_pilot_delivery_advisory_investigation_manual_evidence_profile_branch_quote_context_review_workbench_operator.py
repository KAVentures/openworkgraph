"""Build a metadata-only offline context review authoring workbench.

The original context packet is never embedded in the HTML. The operator
selects the exact local packet and confirms private access before any
text appears. Each row has an independent canonical digest. Filters
affect display only, not the complete choice population. Downloaded
choices record human dispositions, not truth or execution authority.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_review_operator as context_review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = context_review.PREFIX + '-workbench.v1'
PACKAGE = context_review.PREFIX + '-workbench-package.v1'
PIN = 'branch_quote_context_review_workbench_sha256'
HTML = 'private-quote-context-review-workbench.html'
ROSTER_FILE = 'private-quote-context-review-roster.json'
RECEIPT = 'private-quote-context-review-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 6 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + context_review.MAX_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, ROSTER_FILE: context_review.MAX_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_quote_context_review_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline context review script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, packet, script):
    payload = {
        'format': FORMAT,
        'roster': value,
        'roster_bytes_sha256': digest(value),
        'context_packet_bytes_sha256': sha256(packet).hexdigest(),
        'context_packet_byte_count': len(packet),
        'maximum_choices_bytes': context_review.MAX_CHOICES_BYTES,
        'context_text_embedded': False,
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
        '<title>Private OWG selected quote context review</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.55}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'input[type=text]{width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;'
        'border:1px solid #87939d;padding:.8rem}mark{background:#ffdf80;color:#181818}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        '.notice{border-left:4px solid #87939d;padding:.8rem}'
        ':focus-visible{outline:3px solid #769cc9}</style></head><body><main>'
        '<h1>Private selected quote context review</h1>'
        '<p class="notice">Only private context roster metadata is embedded. Explicitly select the exact '
        'retained private context packet and confirm permission to inspect it. All displayed candidate '
        'context is untrusted and may contain sensitive material. The highlighted quotation is an exact '
        'literal match, not a verified source fact or semantic support. Surroundings are taken only from '
        'the already-transformed candidate. No original source artifact is read here. Human dispositions '
        'do not authorize an action or certify completed inspection.</p>'
        '<p>Selected contexts: ' + str(value['original_context_count']) +
        ' · Original literal occurrences: ' + str(value['literal_occurrence_count']) +
        ' · Retained but unselected occurrences: ' + str(value['retained_unselected_occurrence_count']) +
        ' · Unretained occurrences: ' + str(value['unretained_occurrence_count']) + '</p>'
        '<label for="packet-file">Exact retained private selected context JSON</label>'
        '<input id="packet-file" type="file" accept=".json,application/json">'
        '<label><input id="confirm-local-read" type="checkbox"> I confirm permission to inspect the local context file</label>'
        '<button id="load" type="button" disabled>Verify and inspect exact context</button>'
        '<button id="clear" type="button" disabled>Clear private context and choices</button>'
        '<h2>Filter private context rows</h2>'
        '<label for="claim-filter">Claim reference</label>'
        '<select id="claim-filter" disabled><option value="">All claims</option></select>'
        '<label for="state-filter">Disposition filter</label>'
        '<select id="state-filter" disabled><option value="">All dispositions</option>'
        '<option value="unresolved">Unresolved</option>'
        '<option value="unreviewed">Explicitly unreviewed</option>'
        '<option value="no_further_check_requested">No further check requested</option>'
        '<option value="requires_separate_source_check">Requires separate source check</option>'
        '<option value="requires_separate_claim_review">Requires separate claim review</option>'
        '<option value="declined">Declined</option></select>'
        '<section id="rows" aria-label="Explicit private context dispositions"></section>'
        '<p id="counts" aria-live="polite"></p>'
        '<h2>Save private choices</h2><p>Every original context initially has no disposition. '
        'Choose explicitly for every context, even those hidden by filters. Explicitly unreviewed '
        'requires no reason; other dispositions require a bounded single-line private reason. A '
        'checkpoint may contain unresolved contexts and is not accepted as final choices. '
        'The private reason text may itself contain sensitive information.</p>'
        '<button id="download-final" type="button" disabled>Download final context review choices</button>'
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
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private context review workbench HTML exceeds byte budget')
    return raw


def project(receipt, receipt_pin, files, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    value = context_review.roster(receipt, receipt_pin, files)
    packet = files[context.PACKET_FILE]
    script = _script()
    output = {HTML: _html(value, packet, script), ROSTER_FILE: canonical(value)}
    result = {
        'format': PACKAGE,
        'branch_quote_inspection_packet_sha256': receipt_pin,
        'branch_quote_context_review_roster_sha256': value[context_review.ROSTER_PIN],
        'branch_quote_inspection_sha256': value['branch_quote_inspection_sha256'],
        'context_packet_bytes_sha256': sha256(packet).hexdigest(),
        'context_packet_byte_count': len(packet),
        'original_context_count': value['original_context_count'],
        'literal_occurrence_count': value['literal_occurrence_count'],
        'retained_occurrence_count': value['retained_occurrence_count'],
        'unretained_occurrence_count': value['unretained_occurrence_count'],
        'retained_unselected_occurrence_count': value['retained_unselected_occurrence_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'context_text_embedded': False,
        'private_reason_text_embedded': False,
        'source_artifact_text_embedded': False,
        'explicit_local_context_selection_required': True,
        'explicit_permission_confirmation_required': True,
        'every_context_initially_without_disposition': True,
        'filters_do_not_change_original_choice_population': True,
        'checkpoint_distinct_from_final_choices': True,
        'authoritative_local_context_review_validation_required': True,
        'human_context_review_completed': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    require(_script() == script, 'Fixed offline context review script changed during export')
    return output, result


def _package(args, packet_root, receipt_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 5,
            'Complete original retained context packet bindings required')
    root, files, receipt = context_review._material(args, packet_root, receipt_pin, extras=extras)
    output, result = project(receipt, receipt_pin, files, maximum)
    handoffop._write(root, files, context.LIMITS, True)
    return output, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local context review authoring confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local context review authoring and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact context review authoring preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        context._flags(p)
        p.add_argument('--retained-quote-context-packet', type=Path, required=True)
        p.add_argument('--quote-context-packet-sha256', required=True)
        p.add_argument('--max-quote-context-review-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local-quote-context-review-authoring', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (context._arguments(a), a.retained_quote_context_packet,
                a.quote_context_packet_sha256, a.max_quote_context_review_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private context review authoring refused; inspect exact context packet.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
