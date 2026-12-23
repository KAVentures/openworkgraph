"""Build a metadata-only offline masking workbench for an exact excerpt packet.

The exported HTML never embeds the original text. The user must choose
the original local packet, confirm permission to inspect it, and verify
its digest before the browser renders it as untrusted text. The result
is a canonical private choices file, not authorization or a redaction
certificate. The authoritative Python mask operator replays every byte.
"""
import base64
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_excerpt_operator as excerpt
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_mask_operator as masking
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = masking.PREFIX + '-workbench.v1'
PACKAGE = masking.PREFIX + '-workbench-package.v1'
PIN = 'branch_followup_mask_workbench_sha256'
HTML = 'private-material-mask-workbench.html'
ORIGINAL_RECEIPT = 'private-original-excerpt-receipt.json'
RECEIPT = 'private-mask-workbench-receipt.json'
MAX_SCRIPT_BYTES = 128 * 1024
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = MAX_HTML_BYTES + excerpt.MAX_RECEIPT_BYTES + MAX_RECEIPT_BYTES
LIMITS = {HTML: MAX_HTML_BYTES, ORIGINAL_RECEIPT: excerpt.MAX_RECEIPT_BYTES,
          RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _script():
    path = Path(__file__).with_name('pilot_profile_material_mask_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline masking script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(receipt, packet_raw, script):
    payload = {
        'format': FORMAT,
        'receipt': receipt,
        'receipt_bytes_sha256': digest(receipt),
        'packet_bytes_sha256': sha256(packet_raw).hexdigest(),
        'packet_byte_count': len(packet_raw),
        'maximum_choices_bytes': masking.MAX_CHOICES_BYTES,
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
        '<title>Private OWG manual evidence masking</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;margin:1.5rem;line-height:1.55}'
        'main{max-width:70rem;margin:auto}h1,h2{line-height:1.2}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem}'
        'label{display:block;font-weight:600;margin-top:.7rem}'
        'input,select,textarea,button{font:inherit;padding:.35rem;max-width:100%;box-sizing:border-box}'
        'textarea{width:100%;min-height:8rem;font-family:monospace;white-space:pre}'
        'pre{white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #87939d;padding:.8rem}'
        'button{margin:.4rem;padding:.45rem .8rem}code{overflow-wrap:anywhere}'
        'li{margin:.5rem 0}.notice{border-left:4px solid #87939d;padding:.8rem}'
        ':focus-visible{outline:3px solid #769cc9}</style></head><body><main>'
        '<h1>Private evidence masking choices</h1>'
        '<p class="notice">This page embeds only private receipt metadata. Select the original local '
        'excerpt packet and confirm permission to inspect all its text. Source content is untrusted. '
        'Every excerpt requires an explicit disposition; no sensitive data is detected automatically. '
        'A candidate preview is not a privacy or disclosure approval.</p>'
        '<p>Original excerpts: ' + str(receipt['selected_excerpt_count']) +
        ' · Original selected bytes: ' + str(receipt['selected_byte_count']) + '</p>'
        '<label for="packet-file">Exact retained private excerpt packet</label>'
        '<input id="packet-file" type="file" accept=".json,application/json">'
        '<label><input id="confirm-local-read" type="checkbox"> I confirm permission to inspect the local packet</label>'
        '<button id="load" type="button" disabled>Verify and load local packet</button>'
        '<button id="clear" type="button" disabled>Clear private source and draft</button>'
        '<section id="rows" aria-label="Original excerpts and explicit masking choices"></section>'
        '<h2>Save private choices</h2><p>Highlight original text and add exact ranges only when '
        'masking is explicitly selected. Adjacent ranges remain separate fixed markers. If your '
        'browser changes line endings, use the Python helper for that excerpt. Every row must '
        'be explicitly resolved for final choices; checkpoints may preserve unresolved rows.</p>'
        '<button id="download-final" type="button" disabled>Download final choices JSON</button>'
        '<button id="download-checkpoint" type="button" disabled>Download private checkpoint</button>'
        '<h2>Restore exact private choices</h2>'
        '<label for="restore-file">Private choices or checkpoint file</label>'
        '<input id="restore-file" type="file" accept=".json,application/json">'
        '<label for="restore-pin">Independently recorded file SHA-256</label>'
        '<input id="restore-pin" type="text" autocomplete="off" spellcheck="false" maxlength="64">'
        '<label><input id="confirm-replacement" type="checkbox"> Replace current unsaved choices</label>'
        '<button id="restore" type="button" disabled>Verify and restore</button>'
        '<p id="status" role="status">Verifying the retained receipt locally.</p>'
        '<p>Last exported file SHA-256: <code id="digest"></code></p>'
        '<noscript>Use the authoritative Python choices helper if JavaScript is unavailable.</noscript>'
        '</main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + encoded +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private masking workbench HTML exceeds byte budget')
    return raw


def project(receipt, receipt_pin, files, maximum):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    metadata, _ = masking._check_packet(receipt, receipt_pin, files)
    packet_raw = files[excerpt.PACKET_FILE]
    script = _script()
    output = {HTML: _html(receipt, packet_raw, script),
              ORIGINAL_RECEIPT: canonical(receipt)}
    result = {
        'format': PACKAGE,
        'branch_followup_excerpt_package_sha256': receipt_pin,
        'original_excerpt_receipt_bytes_sha256': digest(receipt),
        'original_excerpt_packet_bytes_sha256': sha256(packet_raw).hexdigest(),
        'original_excerpt_packet_byte_count': len(packet_raw),
        'original_excerpt_count': len(metadata),
        'original_excerpt_byte_count': receipt['selected_byte_count'],
        'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(output),
        'source_text_embedded': False,
        'explicit_local_file_selection_required': True,
        'explicit_permission_confirmation_required': True,
        'every_excerpt_initially_unresolved': True,
        'checkpoint_distinct_from_final_choices': True,
        'authoritative_local_mask_validation_required': True,
        'external_distribution_authorized': False,
        'source_redaction_verified': False,
        'execution_authorized': False,
    }
    result[PIN] = digest(result)
    output[RECEIPT] = canonical(result)
    handoffop._bounded(output, LIMITS, maximum)
    require(_script() == script, 'Fixed offline masking script changed during export')
    return output, result


def _package(args, excerpt_root, receipt_pin, maximum, extras=()):
    require(isinstance(args, (tuple, list)) and len(args) == 6 and matrix.pin(receipt_pin),
            'Complete original retained excerpt bindings required')
    root = clientop._root(Path(excerpt_root), verify=True)
    files, receipt = excerpt._material(*args, extras=[root, *extras])
    require(receipt[excerpt.PIN] == receipt_pin, 'Original exact retained excerpt receipt changed')
    handoffop._write(root, files, excerpt.LIMITS, True)
    output, result = project(receipt, receipt_pin, files, maximum)
    handoffop._write(root, files, excerpt.LIMITS, True)
    return output, result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private local masking authoring confirmation required')
    return _package(*args)[1]


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local masking authoring and independently retained preview required')
    root = clientop._root(Path(target), verify=verify)
    files, result = _package(*args, extras=[root])
    require(result[PIN] == expected, 'Original exact masking authoring preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        excerpt._flags(p)
        p.add_argument('--retained-excerpt-package', type=Path, required=True)
        p.add_argument('--excerpt-package-sha256', required=True)
        p.add_argument('--max-mask-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local-mask-authoring', action='store_true', required=True)
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (excerpt._arguments(a), a.retained_excerpt_package,
                a.excerpt_package_sha256, a.max_mask_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private masking authoring refused; inspect exact original excerpt package.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
