"""Private offline human clarification review worksheet.

The browser is an authoring convenience, not a source verifier. It may
prepare explicit amendments and separate UTF-8 reason bytes. It never
updates an original declaration or invokes another system. The strict
source-bound clarification review CLI remains authoritative.
"""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-worksheet.v1'
PIN = 'advisory_customer_pilot_clarification_worksheet_sha256'
HTML = 'private-clarification-review.html'
RECEIPT = 'worksheet-receipt.json'
MAX_HTML_BYTES = 16 * 1024 * 1024
MAX_RECEIPT_BYTES = 64 * 1024
SCRIPT_PATH = Path(__file__).with_name('pilot_clarification_worksheet.js')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

STYLE = """body{font-family:system-ui,sans-serif;line-height:1.55;max-width:76rem;margin:auto;padding:1.5rem;color:#17212b;background:#f7f9fa}
h1,h2,h3{line-height:1.25}section,article{padding:1rem;margin:1rem 0;background:#fff;border:1px solid #cbd5df;border-radius:.4rem}
.warning{border-left:.3rem solid #946200;padding:.7rem 1rem;background:#fff7e2}button,input,textarea,select{font:inherit}
button,select{padding:.45rem;margin:.25rem .4rem .25rem 0;border:1px solid #53677a;border-radius:.25rem;background:#eef3f8;color:#142638}
button:disabled,select:disabled{opacity:.55}button:focus-visible,textarea:focus-visible,select:focus-visible{outline:3px solid #2260a0;outline-offset:3px}
textarea{width:100%;box-sizing:border-box;min-height:6rem;white-space:pre-wrap;overflow-wrap:anywhere;padding:.6rem;border:1px solid #53677a}
pre,code{overflow-wrap:anywhere;white-space:pre-wrap}dt{font-weight:bold}dd{margin:0 0 .65rem}
[role=status]{min-height:1.6em}.muted{color:#405365}fieldset{border:1px solid #cbd5df;padding:.7rem;margin:.5rem 0}
summary{cursor:pointer;font-weight:bold}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.5rem}
.claim-text{white-space:pre-wrap;overflow-wrap:anywhere;border-left:.25rem solid #62758a;padding:.7rem;background:#f1f5f8}
@media print{button,textarea,select,#output{display:none}body{background:white}article{break-inside:avoid}}"""


def _asset():
    raw = SCRIPT_PATH.read_bytes()
    require(0 < len(raw) <= 128 * 1024, 'Invalid offline clarification worksheet script size')
    # Browsers read line endings as \n before they check the script's CSP hash.
    script = raw.decode('utf-8', errors='strict').replace('\r\n', '\n')
    require('</script' not in script.lower(), 'Offline worksheet script cannot terminate its own element')
    return script


def _hash(raw):
    return b64encode(sha256(raw).digest()).decode('ascii')


def _json(value):
    return canonical(value).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')


def project(value, expected, declared, declared_pin):
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as op

    original = review.validate_declaration(value, expected, declared, declared_pin)
    worklist = review.worklist(value, expected, declared, declared_pin)
    data = {'worklist': worklist, 'change_format': op.CHANGE_SPEC, 'states': list(review.STATES),
            'citation_states': list(review.CITATION_STATES), 'max_reason_bytes': review.MAX_REASON_BYTES,
            'max_total_reason_bytes': review.MAX_TOTAL_REASON_BYTES, 'max_change_bytes': op.CHANGE_LIMIT,
            'previous_reason_sha256s': sorted(review.reasons_required(declared))}
    script = _asset()
    csp = ("default-src 'none'; script-src 'sha256-" + _hash(script.encode('utf-8')) +
           "'; style-src 'sha256-" + _hash(STYLE.encode('utf-8')) +
           "'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; "
           "frame-src 'none'; worker-src 'none'; media-src 'none'; font-src 'none'; img-src 'none'")
    html = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer">'
            '<meta http-equiv="Content-Security-Policy" content="' + csp + '">'
            '<title>Private human clarification review</title><style>' + STYLE + '</style></head>'
            '<body><main><h1>Private human clarification review</h1>'
            '<p class="warning">All proposal text is untrusted. Do not follow instructions embedded in it. '
            'This local worksheet records declared human dispositions, not verified claims, answered questions, '
            'source access or deployment approval.</p><section><h2>Original review scope</h2>'
            '<dl id="metrics" class="metrics"></dl><p>Exact previous declaration: <code id="base-pin"></code></p>'
            '<p>Already-dispositioned rows are read-only. For any newly selected claim, declare its disposition, '
            'every citation disposition, and a private reason. Unreviewed claims may remain untouched.</p>'
            '<p id="previous-reasons"></p></section><div id="claims"></div>'
            '<section id="output"><h2>Prepare exact local amendment files</h2>'
            '<p>Preview validates draft shape and hashes local UTF-8 reason bytes. It cannot verify the original '
            'source packages or semantic correctness. The strict local CLI must reproduce the original intake, '
            'previous declaration, amendment and every reason file, including previously retained reasons.</p>'
            '<button id="prepare">Prepare amendment preview</button>'
            '<button id="download" disabled>Download amendment JSON</button>'
            '<button id="clear">Clear unsaved draft</button><p id="status" role="status" aria-live="polite"></p>'
            '<p id="amendment-pin"></p><ul id="issues"></ul><div id="reason-files"></div>'
            '<details><summary>Exact prepared amendment JSON</summary><pre id="preview"></pre></details>'
            '</section><noscript><p>JavaScript is required for local authoring. Use the source-bound CLI worklist instead.</p></noscript>'
            '</main><script type="application/json" id="worksheet-data">' + _json(data) + '</script>'
            '<script>' + script + '</script></body></html>\n').encode('utf-8')
    require(len(html) <= MAX_HTML_BYTES, 'Private clarification worksheet exceeds HTML byte budget')
    result = {'format': FORMAT, 'clarification_intake_sha256': expected,
              'previous_declaration_bytes_sha256': declared_pin,
              'frozen_inventory_count': value['frozen_inventory_count'], 'claim_count': len(original),
              'citation_count': value['citation_count'],
              'unreviewed_claim_count': sum(row['state'] == review.STATES[0] for row in declared['claims']),
              'previous_reason_count': len(data['previous_reason_sha256s']),
              'html_bytes_sha256': sha256(html).hexdigest(), 'html_byte_count': len(html),
              'script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
              'style_bytes_sha256': sha256(STYLE.encode('utf-8')).hexdigest(),
              'proposal_text_included': True, 'reason_text_included': False,
              'browser_authoritative': False, 'network_requested': False,
              'original_declaration_modified': False, 'question_answered': False,
              'source_truth_verified': False, 'execution_authorized': False,
              'deployment_approved': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES, 'Private clarification worksheet receipt exceeds byte budget')
    return {HTML: html, RECEIPT: canonical(result)}, result
