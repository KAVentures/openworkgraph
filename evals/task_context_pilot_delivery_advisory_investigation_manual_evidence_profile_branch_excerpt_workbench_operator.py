"""Author an offline local excerpt scope from an exact retained material receipt.

The HTML embeds metadata only, never original artifact bytes. A person
explicitly selects a local file, verifies its retained digest, highlights
a range, and downloads canonical scope metadata. The authoritative
excerpt operator reproduces the original sources and all selected bytes.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_material_operator as material
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = excerpt.PREFIX + '-workbench.v1'
PACKAGE = excerpt.PREFIX + '-workbench-package.v1'
PIN = 'branch_followup_excerpt_workbench_sha256'
HTML = 'private-material-excerpt-workbench.html'
MATERIAL_RECEIPT = 'private-original-material-receipt.json'
RECEIPT = 'private-excerpt-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + material.MAX_RECEIPT_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, MATERIAL_RECEIPT: material.MAX_RECEIPT_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_material_excerpt_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline excerpt script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(receipt, script):
    payload = {
        'format': FORMAT,
        'receipt': receipt,
        'receipt_bytes_sha256': digest(receipt),
        'maximum_scope_bytes': excerpt.MAX_SCOPE_BYTES,
        'source_text_embedded': False,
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
        '<title>Private OWG material excerpt selection</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.55}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,textarea,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'textarea{width:100%;min-height:20rem;font-family:monospace;white-space:pre}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        'li{margin:.5rem 0;overflow-wrap:anywhere}.notice{border-left:4px solid #87939d;padding:.8rem}'
        ':focus-visible{outline:3px solid #769cc9}</style></head><body><main>'
        '<h1>Private material excerpt selection</h1>'
        '<p class="notice">Only the original receipt metadata is embedded. Choose a permitted local '
        'retained material file explicitly; its text is never sent anywhere or interpreted as instructions. '
        'Opening the selected file displays its complete text locally. Ensure permission to inspect it. '
        'A range selection does not authorize disclosure or establish privacy redaction.</p>'
        '<p>Retained artifacts: ' + str(receipt['retained_artifact_count']) +
        ' · Original raw bytes: ' + str(receipt['retained_material_byte_count']) + '</p>'
        '<label for="artifact">Explicit eligible artifact</label>'
        '<select id="artifact"><option value="">Choose an artifact</option></select>'
        '<label for="source-file">Exact retained local file</label><input id="source-file" type="file">'
        '<label><input id="confirm-local-read" type="checkbox"> I confirm permission to inspect this file locally</label>'
        '<button id="load" type="button" disabled>Verify and display local file</button>'
        '<label for="source-view">Exact local text (read-only; highlight an explicit range)</label>'
        '<textarea id="source-view" readonly spellcheck="false" autocomplete="off"></textarea>'
        '<button id="add-range" type="button" disabled>Add highlighted range</button>'
        '<button id="clear-source" type="button" disabled>Clear local source view</button>'
        '<h2>Selected exact byte ranges</h2><p>The scope contains only provenance metadata, '
        'not selected or omitted text. Remove any range that should not be retained.</p>'
        '<ol id="ranges"></ol>'
        '<button id="download" type="button" disabled>Download private excerpt scope JSON</button>'
        '<p id="status" role="status">Verifying the retained receipt locally.</p>'
        '<p>Last exported scope file SHA-256: <code id="digest"></code></p>'
        '<noscript>Use the authoritative Python scope helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private excerpt workbench HTML exceeds byte budget')
    return raw


def project(receipt, receipt_pin, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    artifacts = excerpt._check_receipt(receipt, receipt_pin)
    script = _script()
    files = {HTML: _html(receipt, script), MATERIAL_RECEIPT: canonical(receipt)}
    result = {
        'format': PACKAGE,
        'branch_followup_material_package_sha256': receipt_pin,
        'material_receipt_bytes_sha256': digest(receipt),
        'retained_artifact_count': len(artifacts),
        'eligible_text_artifact_count': sum(row['declared_kind'] in excerpt.ELIGIBLE_KINDS
                                            for row in artifacts.values()),
        'retained_material_byte_count': receipt['retained_material_byte_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(files),
        'source_text_embedded': False,
        'explicit_local_file_selection_required': True,
        'explicit_permission_confirmation_required': True,
        'explicit_range_selection_required': True,
        'scope_authoritative_validation_required': True,
        'external_distribution_authorized': False,
        'source_redaction_verified': False,
        'execution_authorized': False,
    }
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    handoffop._bounded(files, LIMITS, maximum)
    require(_script() == script, 'Fixed offline excerpt script changed during export')
    return files, result


def _package(args, material_root, receipt_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original material retention bindings required')
    root = clientop._root(Path(material_root), verify=True)
    files, receipt = material._material(*args, extras=[root, *extras])
    require(receipt[material.PIN] == receipt_pin, 'Original exact retained material receipt changed')
    handoffop._write(root, files, material._limits(receipt['retained_artifact_count']), True)
    output, result = project(receipt, receipt_pin, maximum)
    handoffop._write(root, files, material._limits(receipt['retained_artifact_count']), True)
    return output, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local excerpt authoring confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local excerpt authoring and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact excerpt authoring preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        material._flags(p)
        p.add_argument('--retained-material-package', type=Path, required=True)
        p.add_argument('--material-package-sha256', required=True)
        p.add_argument('--max-excerpt-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local-excerpt-authoring', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (material._arguments(a), a.retained_material_package,
                a.material_package_sha256, a.max_excerpt_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private excerpt authoring refused; inspect exact retained material and local bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
