"""Self-contained offline authoring worksheet for private source profiles.

The worksheet contains only field definitions and a pinned optional
parent identity, never source paths or inherited binding values.
The browser authors one canonical input file, not a profile,
confirmation, authorization or command. Python remains authoritative.
"""
import argparse
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-manual-evidence-profile-worksheet.v1'
PIN = 'manual_evidence_profile_worksheet_sha256'
PACKAGE = 'openworkgraph.delivery-advisory-manual-evidence-profile-worksheet-package.v1'
PACKAGE_PIN = 'manual_evidence_profile_worksheet_package_sha256'
HTML = 'private-source-binding-workbench.html'
WORKSHEET = 'private-blank-source-binding-worksheet.json'
RECEIPT = 'private-source-binding-worksheet-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 1024 * 1024
MAX_WORKSHEET_BYTES = 256 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: MAX_WORKSHEET_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def worksheet(stage, parent=None, parent_pin=None):
    target = profile.fields(stage)
    before = {}
    parent_stage = None
    if parent is not None:
        parent = profile.validate(parent, parent_pin)
        parent_stage = parent['stage']
        before = profile.fields(parent_stage)
        require(set(before) < set(target) and all(before[name] == target[name] for name in before),
                'Worksheet target must strictly extend unchanged existing source binding contract')
    else:
        require(parent_pin is None, 'Parent digest requires exact retained parent source profile')
    fields = [{
        'flag': name, 'kind': field.kind, 'choices': list(field.choices), 'value': None,
    } for name, field in target.items() if name not in before]
    value = {
        'format': FORMAT, 'stage': stage, 'parent_stage': parent_stage,
        'parent_profile_bytes_sha256': parent_pin,
        'inherited_source_binding_count': len(before), 'total_source_binding_count': len(target),
        'new_source_binding_count': len(fields), 'source_fields': fields,
        'maximum_input_bytes': profile.MAX_BYTES, 'maximum_path_characters': profile.MAX_PATH_CHARS,
        'maximum_byte_limit': profile.MAX_LIMIT, 'binding_input_format': profile.INPUT,
        'source_values_included': False, 'source_artifacts_verified': False,
        'local_confirmation_stored': False, 'execution_authorized': False,
    }
    value[PIN] = digest(value)
    require(0 < len(canonical(value)) <= MAX_WORKSHEET_BYTES, 'Private binding worksheet exceeds byte budget')
    return value


def _script():
    path = Path(__file__).with_name('pilot_manual_evidence_profile_worksheet.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline binding worksheet script invalid or exceeds byte budget')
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
        '<meta name="referrer" content="no-referrer">'
        '<title>Private OWG source binding worksheet</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:.8rem;margin:.7rem 0;border-radius:.5rem;overflow-wrap:anywhere}'
        'article p{margin:.4rem 0}label{display:block;font-weight:600}'
        'input,select,button{font:inherit;padding:.3rem;max-width:100%}input,select{display:block;width:95%;margin:.3rem 0}'
        'button{margin:.3rem;padding:.4rem .8rem}code{overflow-wrap:anywhere}'
        ':focus-visible{outline:3px solid #769cc9}.notice{border-left:4px solid #87939d;padding:.8rem}'
        '</style></head><body><main><h1>Private source binding worksheet</h1>'
        '<p class="notice">This page authors a local canonical binding input only. It never reads source '
        'files, verifies their contents, invokes a command or stores authorization. '
        'Enter independently recorded paths, digests and limits. Do not enter credentials. '
        'Keep all downloaded bindings private; paths may disclose sensitive local information.</p>'
        '<p>Target stage: <strong>' + value['stage'] + '</strong> · New source fields: ' +
        str(value['new_source_binding_count']) + ' · Inherited fields: ' +
        str(value['inherited_source_binding_count']) + '</p>'
        '<p>Inherited binding values are never embedded in this page. '
        'A parent profile, if required, is verified separately by the authoritative CLI. '
        'All fields begin unresolved; no values are inferred or automatically selected.</p>'
        '<section id="fields" aria-label="Explicit source binding fields"></section>'
        '<h2>Save private bindings</h2><p>Download canonical JSON and record its digest independently. '
        'The existing create-preview or extend-preview operation validates the input on your actual system. '
        'Local browser checks do not prove canonical filesystem paths, source authenticity, or authority.</p>'
        '<button type="button" id="download" disabled>Download private binding input JSON</button>'
        '<button type="button" id="copy" disabled>Copy SHA-256 only</button>'
        '<p><code id="digest"></code></p><p id="status" role="status">JavaScript required for local authoring.</p>'
        '<ul id="issues" aria-live="polite"></ul><noscript>Use the Python input helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="worksheet-data">' + payload +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private binding worksheet HTML exceeds byte budget')
    return raw


def project(stage, parent, parent_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    value = worksheet(stage, parent, parent_pin)
    script = _script()
    files = {HTML: _html(value, script), WORKSHEET: canonical(value)}
    receipt = {
        'format': PACKAGE, 'worksheet_sha256': value[PIN], 'stage': stage,
        'parent_stage': value['parent_stage'], 'parent_profile_bytes_sha256': parent_pin,
        'new_source_binding_count': value['new_source_binding_count'],
        'inherited_source_binding_count': value['inherited_source_binding_count'],
        'total_source_binding_count': value['total_source_binding_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'source_values_included': False, 'source_artifacts_verified': False,
        'local_confirmation_stored': False, 'execution_authorized': False,
        'fixed_offline_script_only': True, 'explicit_user_download_required': True,
        'authoritative_local_profile_validation_required': True,
    }
    receipt[PACKAGE_PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline worksheet script changed during export')
    return files, receipt, value


def _package(stage, maximum, parent_path=None, parent_pin=None, extras=()):
    parent = None
    if parent_path is not None:
        parent_path = Path(profile._path(str(parent_path)))
        operator._separate([parent_path, *map(Path, extras)])
        raw, parent = profile._read_profile(parent_path, parent_pin)
        fields = profile.fields(parent['stage'])
        for name, binding in parent['bindings'].items():
            if fields[name].kind == 'path':
                for extra in extras:
                    operator._separate([Path(binding), Path(extra)])
    else:
        require(parent_pin is None, 'Parent digest requires exact retained parent source profile')
    files, receipt, value = project(stage, parent, parent_pin, maximum)
    if parent_path is not None:
        reviewop._repeat(parent_path, raw, profile.MAX_BYTES)
    return files, receipt, value


def preview(stage, maximum, parent_path=None, parent_pin=None, *, confirmed=False):
    require(confirmed is True, 'Explicit private local binding worksheet preview required')
    return _package(stage, maximum, parent_path, parent_pin)[1]


def retain(stage, maximum, parent_path=None, parent_pin=None, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact private worksheet preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt, _ = _package(stage, maximum, parent_path, parent_pin, [root])
    require(receipt[PACKAGE_PIN] == expected, 'Original exact private binding worksheet preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--stage', choices=tuple(profile.STAGES), required=True)
        p.add_argument('--max-worksheet-bytes', type=int, required=True)
        p.add_argument('--parent-profile', type=Path)
        p.add_argument('--parent-profile-sha256')
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.stage, a.max_worksheet_bytes, a.parent_profile, a.parent_profile_sha256)
        receipt = (preview(*args, confirmed=True) if a.operation == 'preview'
                   else retain(*args, target=a.output, expected=a.expected_sha256,
                               verify=a.operation == 'verify', confirmed=True))
        print(canonical(receipt).decode('ascii') if a.show_private_json else receipt[PACKAGE_PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private binding worksheet refused; inspect exact stage and optional parent profile bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
