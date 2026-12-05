"""Single-reproduction private inspection package for a clarification session.

A package combines the exact retained human review, explicit trace,
bounded dossier selection and readable static dossier. It is not a cache:
the caller must reproduce the original sources for each preview, export
or verification. Output never includes source paths, reason bytes or
original AI question text. Dossier proposal inclusion is explicit.
"""
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier as dossier
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_dossier_render as render
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-inspection-package.v1'
PIN = 'advisory_customer_pilot_clarification_inspection_package_sha256'
REVIEW = 'human-clarification-review.json'
TRACE = 'human-question-trace.json'
SELECTION = 'private-dossier-selection.json'
JSON = render.JSON
HTML = render.HTML
RECEIPT = 'inspection-package-receipt.json'
MAX_RECEIPT_BYTES = 64 * 1024
MIN_PACKAGE_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 80 * 1024 * 1024
LIMITS = {REVIEW: review.MAX_BYTES, TRACE: trace.MAX_BYTES, SELECTION: dossier.MAX_SPEC_BYTES,
          JSON: dossier.MAX_BYTES, HTML: render.MAX_HTML_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _package(context, spec, spec_pin, maximum):
    matrix.integer(maximum, MIN_PACKAGE_BYTES, MAX_PACKAGE_BYTES)
    result = dossier._project_context(context, spec, spec_pin)
    files = {REVIEW: canonical(context['review']), TRACE: canonical(context['trace']),
             SELECTION: canonical(spec), JSON: canonical(result), HTML: render.render(result)}
    entries = []
    for name, raw in files.items():
        require(0 < len(raw) <= LIMITS[name], 'Private inspection artifact exceeds individual byte limit')
        entries.append({'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()})
    receipt = {'format': FORMAT, 'clarification_intake_sha256': result['clarification_intake_sha256'],
               'clarification_review_sha256': context['review'][review.PIN],
               'trace_sha256': context['trace'][trace.PIN], 'dossier_sha256': result[dossier.PIN],
               'dossier_specification_bytes_sha256': spec_pin,
               'frozen_inventory_count': result['frozen_inventory_count'],
               'original_packet_item_count': result['original_packet_item_count'],
               'selected_dossier_item_count': result['selected_dossier_item_count'],
               'original_selected_question_count': result['original_selected_question_count'],
               'included_question_count': result['included_question_count'],
               'original_claim_count': result['original_claim_count'],
               'included_claim_count': result['included_claim_count'],
               'original_citation_count': result['original_citation_count'],
               'included_citation_count': result['included_citation_count'],
               'source_detail_mode': result['source_detail_mode'],
               'proposal_text_mode': result['proposal_text_mode'],
               'files': entries, 'payload_byte_count': sum(row['byte_count'] for row in entries),
               'max_package_bytes': maximum, 'private_stable_identifiers_included': True,
               'original_question_text_included': False, 'reason_text_included': False,
               'source_truth_verified': False, 'question_answered': False,
               'original_gate_resolved': False, 'execution_authorized': False,
               'external_distribution_authorized': False, 'network_requested': False}
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    require(len(files[RECEIPT]) <= MAX_RECEIPT_BYTES
            and sum(map(len, files.values())) <= maximum,
            'Private inspection package exceeds explicit byte budget; no artifacts silently omitted')
    return files, receipt


def project(args, trace_spec, trace_pin, spec, spec_pin, maximum):
    context = dossier._context(args, trace_spec, trace_pin)
    return _package(context, spec, spec_pin, maximum)


def validate_report(args, trace_spec, trace_pin, spec, spec_pin, maximum, receipt, expected):
    require(matrix.pin(expected) and receipt.get(PIN) == expected,
            'Independent exact private inspection receipt required')
    files, rebuilt = project(args, trace_spec, trace_pin, spec, spec_pin, maximum)
    require(rebuilt == receipt, 'Retained private inspection receipt differs from source reproduction')
    return files
