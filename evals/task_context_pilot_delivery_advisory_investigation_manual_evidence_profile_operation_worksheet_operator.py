"""Self-contained offline authoring of fresh local operation controls.

The page contains only the exact profile digest, fixed operation
contract and blank field definitions. It does not contain existing
source bindings, issue a command, store a confirmation or authorize
disclosure. The separate operation runner revalidates the file.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operation_operator as operation
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-profile-operation-worksheet-package.v1'
PIN = 'profile_operation_worksheet_package_sha256'
HTML = 'private-operation-controls-workbench.html'
WORKSHEET = 'private-blank-operation-controls-worksheet.json'
RECEIPT = 'private-operation-controls-worksheet-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: operation.MAX_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_manual_evidence_operation_worksheet.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline operation authoring script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, script):
    payload = canonical(value).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    script_hash = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    header = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'sha256-' + script_hash + '\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'; connect-src \'none\'; object-src \'none\'">'
        '<meta name="referrer" content="no-referrer"><title>Private OWG operation controls</title>'
        '<style>:root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}'
        'main{max-width:70rem;margin:auto}article{border:1px solid #87939d;padding:.8rem;margin:.7rem 0}'
        'label{display:block;font-weight:600}input,textarea,select,button{font:inherit;padding:.3rem;max-width:100%}'
        'input,textarea,select{display:block;width:95%;margin:.3rem 0}article p{margin:.4rem 0}'
        'code{overflow-wrap:anywhere}button{margin:.3rem;padding:.4rem .8rem}'
        ':focus-visible{outline:3px solid #769cc9}.notice{border-left:4px solid #87939d;padding:.8rem}'
        '</style></head><body><main><h1>Private operation controls</h1>'
        '<p class="notice">This page prepares one local typed input file. It does not execute a command, '
        'read evidence, check source files, authenticate a person or grant authorization. '
        'No source binding values or confirmations are embedded. Do not enter credentials.</p>'
        '<p>Profile stage: <strong>' + value['stage'] + '</strong> · Operation: <strong>' +
        value['local_operation'] + '</strong> · Reused source bindings: ' +
        str(value['source_binding_count']) + '</p>'
        '<p>Required fresh fields: ' + str(value['required_fresh_field_count']) +
        ' · Optional fields: ' + str(value['optional_fresh_field_count']) + '</p>'
        '<p>All controls start empty. Optional fields can be omitted. Output locations and preview pins, '
        'when requested, must be independently supplied.</p>'
        '<p>Private JSON disclosure at invocation: ' +
        ('explicitly required' if value['explicit_private_json_required_at_invocation'] else
         'allowed only by fresh opt-in' if value['private_json_opt_in_allowed'] else 'not allowed') +
        '. No disclosure preference is stored in this file.</p>'
        '<section id="fields" aria-label="Explicit fresh operation controls"></section>'
        '<h2>Save private controls</h2><p>Download canonical JSON, record its SHA-256 independently, '
        'and run the separate local preflight with the exact profile and operation. '
        'The final invocation needs fresh confirmation, the independently recorded preflight digest, '
        'and any required explicit disclosure opt-in. The original source-bound operator remains authoritative.</p>'
        '<button type="button" id="download" disabled>Download private controls</button>'
        '<button type="button" id="copy" disabled>Copy SHA-256 only</button><p><code id="digest"></code></p>'
        '<p id="status" role="status">JavaScript required for local authoring.</p><ul id="issues" aria-live="polite"></ul>'
        '<noscript>Use the Python controls helper if JavaScript is unavailable.</noscript></main>'
    )
    raw = (header + '<script type="application/json" id="worksheet-data">' + payload +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private operation worksheet HTML exceeds byte budget')
    return raw


def project(value, expected, local_operation, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    blank = operation.worksheet(value, expected, local_operation)
    script = _script()
    files = {HTML: _html(blank, script), WORKSHEET: canonical(blank)}
    receipt = {
        'format': FORMAT, 'worksheet_sha256': blank[operation.WORKSHEET_PIN],
        'profile_bytes_sha256': expected, 'stage': blank['stage'], 'local_operation': local_operation,
        'source_binding_count': blank['source_binding_count'],
        'required_fresh_field_count': blank['required_fresh_field_count'],
        'optional_fresh_field_count': blank['optional_fresh_field_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'fixed_offline_script_only': True, 'explicit_user_download_required': True,
        'authoritative_local_preflight_required': True,
        'fresh_local_confirmation_required_at_invocation': True,
        **dict.fromkeys(operation.FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline operation worksheet script changed during export')
    return files, receipt


def _package(path, expected, local_operation, maximum, extras=()):
    path = Path(profile._path(str(path)))
    protected = [path, *[Path(profile._path(str(item))) for item in extras]]
    operator._separate(protected)
    raw, value = profile._read_profile(path, expected)
    operation._separate_sources(value, protected)
    files, receipt = project(value, expected, local_operation, maximum)
    reviewop._repeat(path, raw, profile.MAX_BYTES)
    return files, receipt


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local operation worksheet preview required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact worksheet preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(*args, extras=[root])
    require(receipt[PIN] == expected, 'Original exact private operation worksheet changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--profile', type=Path, required=True)
        p.add_argument('--profile-sha256', required=True)
        p.add_argument('--local-operation', required=True)
        p.add_argument('--max-worksheet-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.profile, a.profile_sha256, a.local_operation, a.max_worksheet_bytes)
        receipt = (preview(*args, confirmed=True) if a.operation == 'preview'
                   else retain(*args, target=a.output, expected=a.expected_sha256,
                               verify=a.operation == 'verify', confirmed=True))
        print(canonical(receipt).decode('ascii') if a.show_private_json else receipt[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private operation worksheet refused; inspect exact profile and operation.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
