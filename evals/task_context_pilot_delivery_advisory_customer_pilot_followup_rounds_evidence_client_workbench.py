"""Self-contained private offline workbench for a single manual AI handoff.

No network, external assets, storage, model invocation or executable source
content. Browser preview is deliberately non-authoritative. The exact raw
response still requires the source-bound Python importer and human review.
"""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_client as client
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-rounds-evidence-client-workbench.v1'
PIN = 'advisory_customer_pilot_rounds_evidence_client_workbench_sha256'
HTML = 'private-offline-review.html'
RECEIPT = 'workbench-receipt.json'
MAX_HTML_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

STYLE = """body{font-family:system-ui,sans-serif;line-height:1.55;max-width:76rem;margin:auto;padding:1.5rem;color:#17212b;background:#f7f9fa}
h1,h2{line-height:1.2}main>section{padding:1rem 1.3rem;margin:1.2rem 0;background:white;border:1px solid #cbd5df;border-radius:.5rem}
.warning{border-left:.3rem solid #946200;padding:.7rem 1rem;background:#fff7e2}button,input,textarea{font:inherit}
button{padding:.5rem .85rem;margin:.25rem .4rem .25rem 0;border:1px solid #53677a;border-radius:.25rem;background:#eef3f8;color:#142638}
button:disabled{opacity:.5}button:focus-visible,textarea:focus-visible,input:focus-visible{outline:3px solid #2260a0;outline-offset:3px}
textarea{width:100%;box-sizing:border-box;min-height:12rem;white-space:pre-wrap;overflow-wrap:anywhere;padding:.6rem;border:1px solid #53677a}
pre,code{overflow-wrap:anywhere;white-space:pre-wrap}dt{font-weight:bold}dd{margin:0 0 .65rem}
[role=status]{min-height:1.6em}.muted{color:#405365}fieldset{border:1px solid #cbd5df;padding:.7rem}
summary{cursor:pointer;font-weight:bold}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.5rem}
@media print{button,textarea,fieldset,#response-section{display:none}body{background:white}main>section{break-inside:avoid}}"""

# Script is fixed repository source. It is never constructed from packet
# strings. Keeping it in a separate shipped JS file makes it independently
# testable under Node and keeps browser parsing out of the Python model.
SCRIPT_PATH = Path(__file__).with_name('pilot_evidence_client_workbench.js')


def _asset():
    raw = SCRIPT_PATH.read_bytes()
    require(0 < len(raw) <= 128 * 1024, 'Invalid offline workbench script size')
    # Browsers read line endings as \n before they check the script's CSP hash.
    text = raw.decode('utf-8', errors='strict').replace('\r\n', '\n')
    require('</script' not in text.lower(), 'Offline script cannot terminate its own element')
    return text


def _hash(raw):
    return b64encode(sha256(raw).digest()).decode('ascii')


def _data_json(value):
    # JSON inside a script element is not ordinary HTML text. Escape every
    # angle bracket and ampersand before embedding to prevent a source value
    # from terminating the data element or forming an HTML comment.
    return canonical(value).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')


def project(packet, packet_pin, max_handoff_bytes):
    files, handoff = client.project(packet, packet_pin, max_handoff_bytes)
    script = _asset()
    data = _data_json({'packet': packet, 'packet_pin': packet_pin,
                       'prompt': files[client.PROMPT].decode('ascii'),
                       'template': files[client.TEMPLATE].decode('ascii'),
                       'prompt_bytes_sha256': handoff['prompt_bytes_sha256'],
                       'max_response_bytes': response.MAX_BYTES,
                       'max_question_bytes': response.MAX_TEXT_BYTES,
                       'question_kinds': list(response.QUESTION_KINDS),
                       'states': list(response.STATES)})
    csp = ("default-src 'none'; script-src 'sha256-" + _hash(script.encode('utf-8')) +
           "'; style-src 'sha256-" + _hash(STYLE.encode('utf-8')) +
           "'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; "
           "frame-src 'none'; worker-src 'none'; media-src 'none'; font-src 'none'; img-src 'none'")
    html = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<meta http-equiv="Content-Security-Policy" content="' + csp + '">'
            '<title>Private offline evidence review</title><style>' + STYLE + '</style></head>'
            '<body><main><h1>Private offline evidence review</h1>'
            '<p class="warning">This file contains private retained evidence. It does not authorize disclosure, '
            'an external AI call, execution, or a business decision. Review the intended recipient separately.</p>'
            '<section aria-labelledby="packet-heading"><h2 id="packet-heading">1. Inspect the selected capsule</h2>'
            '<dl id="packet-metrics" class="metrics"></dl><p>Packet digest: <code id="packet-pin"></code></p>'
            '<details><summary>Exact capsule JSON</summary><pre id="packet-json"></pre></details>'
            '</section><section aria-labelledby="prompt-heading"><h2 id="prompt-heading">2. Manual AI handoff</h2>'
            '<p>Copy or download only after you have independently authorized the receiving AI client. '
            'The fixed prompt treats source values as untrusted. It does not guarantee model compliance.</p>'
            '<fieldset><legend>Explicit disclosure acknowledgment</legend>'
            '<label><input id="disclosure" type="checkbox"> I have separately reviewed the receiving client and its data access.</label>'
            '</fieldset><label for="prompt">Exact client prompt (read-only)</label><textarea id="prompt" readonly spellcheck="false"></textarea>'
            '<p class="muted">Prompt byte digest: <code id="prompt-pin"></code></p>'
            '<button id="copy-prompt" disabled>Copy prompt</button><button id="download-prompt" disabled>Download prompt</button>'
            '<p id="prompt-status" role="status" aria-live="polite"></p>'
            '<details><summary>Response template</summary><pre id="template-json"></pre></details></section>'
            '<section id="response-section" aria-labelledby="response-heading"><h2 id="response-heading">3. Retain the returned JSON</h2>'
            '<p>Paste the original returned JSON, or choose a UTF-8 JSON file. The preview checks structure and references only. '
            'It cannot establish source truth or detect all invalid raw JSON encodings or duplicate keys. '
            'The source-bound CLI importer remains authoritative for exact bytes and strict parsing.</p>'
            '<label for="response-file">Choose an original response file (optional)</label>'
            '<input id="response-file" type="file" accept=".json,application/json">'
            '<p><label for="response-text">Returned JSON (untrusted)</label></p>'
            '<textarea id="response-text" spellcheck="false"></textarea>'
            '<button id="preview-response">Preview structure</button><button id="download-response" disabled>Download retained response bytes</button>'
            '<button id="clear-response">Clear local response</button>'
            '<p id="response-status" role="status" aria-live="polite"></p>'
            '<p id="response-digest"></p><ul id="response-issues"></ul>'
            '<p>Import the retained bytes with the original packet digest and the strict local raw-response command. '
            'Inspect all proposed questions before using them. No review disposition has been recorded.</p></section>'
            '<noscript><p>JavaScript is required for this local workbench. Use the retained text handoff and CLI instead.</p></noscript>'
            '</main><script type="application/json" id="workbench-data">' + data + '</script>'
            '<script>' + script + '</script></body></html>\n').encode('utf-8')
    require(len(html) <= MAX_HTML_BYTES, 'Private offline workbench exceeds HTML byte budget')
    result = {'format': FORMAT, 'packet_sha256': packet_pin, 'handoff_sha256': handoff[client.PIN],
              'max_handoff_bytes': max_handoff_bytes, 'html_bytes_sha256': sha256(html).hexdigest(),
              'html_byte_count': len(html), 'script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
              'style_bytes_sha256': sha256(STYLE.encode('utf-8')).hexdigest(),
              'selected_item_count': packet['selected_item_count'],
              'frozen_inventory_count': packet['frozen_inventory_count'],
              'mode': packet['mode'], 'manual_copy_only': True, 'browser_preview_authoritative': False,
              'network_requested': False, 'provider_invoked': False, 'proposal_text_verified': False,
              'original_gate_resolved': False, 'execution_authorized': False,
              'deployment_approved': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES, 'Private offline workbench receipt exceeds byte budget')
    return {HTML: html, RECEIPT: canonical(result)}, result
