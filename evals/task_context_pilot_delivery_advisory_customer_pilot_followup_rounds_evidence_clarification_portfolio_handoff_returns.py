"""Import explicit untrusted returns from an exact portable handoff.

One returned raw JSON file per job, in explicit manifest order. The
existing clarification declaration validator is authoritative. Raw
bytes, canonical declarations and standard response reports stay
separate. Missing returns are never filled or treated as complete.

No human review or source reconciliation is performed here.
"""
from collections import Counter
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_supplement_response_operator as raw_response
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-returns.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_returns_sha256'
RECEIPT = 'private-return-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MIN_BYTES = 16 * 1024
MAX_BYTES = 32 * 1024 * 1024
STATES = ('missing_return', 'retained_untrusted_response')
FALSE_FIELDS = ('recipient_authenticated', 'transmission_verified', 'provider_invoked',
                'response_text_verified', 'human_review_completed', 'coverage_reconciled',
                'source_truth_verified', 'question_answered', 'original_gate_resolved',
                'execution_authorized', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _name(kind, ordinal):
    require(kind in ('raw-response', 'declaration', 'response'), 'Unknown fixed response artifact role')
    return kind + '-' + str(matrix.integer(ordinal, 1, handoff.MAX_JOBS)).zfill(2) + '.json'


def _entry(name, raw):
    return {'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}


def project(manifest, expected, pairs, returns, maximum):
    """Pure reproduction from exact package pairs and independently pinned raw returns."""
    limit = matrix.integer(maximum, MIN_BYTES, MAX_BYTES)
    handoff.expected_names(manifest, expected)
    _, rebuilt = handoff.assemble(pairs, manifest['context_mode'], manifest['disclosure_mode'],
                                  manifest['max_total_bytes'])
    require(rebuilt == manifest, 'Exact original portable handoff changed')
    require(isinstance(returns, (list, tuple)) and 1 <= len(returns) <= manifest['job_count'],
            'Explicit nonempty bounded returned job roster required')
    parsed = {}
    seen_raw = set()
    order = []
    for row in returns:
        require(isinstance(row, (list, tuple)) and len(row) == 3,
                'Complete returned job ordinal, raw bytes and independent byte digest required')
        ordinal, raw, pin = row
        matrix.integer(ordinal, 1, manifest['job_count'])
        require(ordinal not in parsed and matrix.pin(pin) and pin not in seen_raw,
                'Repeated returned job or exact raw response')
        parsed[ordinal] = (raw, pin, raw_response.decode_raw(raw, pin))
        seen_raw.add(pin)
        order.append(ordinal)
    require(order == sorted(order), 'Explicit returned jobs must retain manifest ordinal order')
    files = {}
    limits = {}
    entries = []
    states = Counter()
    claim_count = 0
    citation_count = 0
    item_count = 0
    raw_count = 0
    for job, (packet, extra) in zip(manifest['jobs'], pairs):
        ordinal = job['job_ordinal']
        common = {'job_ordinal': ordinal, 'packet_sha256': job['packet_sha256'],
                  'supplement_sha256': job['supplement_sha256'],
                  'supplemented_packet_item_count': job['supplemented_packet_item_count']}
        if ordinal not in parsed:
            entries.append({**common, 'state': STATES[0], 'raw_response_bytes_sha256': None,
                            'declaration_bytes_sha256': None, 'response_sha256': None,
                            'raw_response_byte_count': 0, 'claim_count': 0, 'citation_count': 0,
                            'response_state_counts': None, 'files': [], 'human_review_completed': False})
            continue
        raw, pin, declared = parsed[ordinal]
        declaration_pin = digest(declared)
        report = response.project(packet, packet[evidence.PIN], extra, extra[supplement.PIN],
                                  declared, declaration_pin)
        require(report['packet_sha256'] == job['packet_sha256']
                and report['supplement_sha256'] == job['supplement_sha256']
                and report['supplemented_packet_item_count'] == job['supplemented_packet_item_count'],
                'Returned clarification differs from exact original handoff job')
        values = ((_name('raw-response', ordinal), raw, raw_response.RAW_LIMIT),
                  (_name('declaration', ordinal), canonical(declared), response.MAX_BYTES),
                  (_name('response', ordinal), canonical(report), response.MAX_BYTES))
        artifacts = []
        for name, content, maximum_file in values:
            require(0 < len(content) <= maximum_file, 'Retained return artifact exceeds byte limit')
            files[name] = content
            limits[name] = maximum_file
            artifacts.append(_entry(name, content))
        states.update(report['state_counts'])
        claim_count += report['claim_count']
        citation_count += report['citation_count']
        item_count += report['supplemented_packet_item_count']
        raw_count += len(raw)
        entries.append({**common, 'state': STATES[1], 'raw_response_bytes_sha256': pin,
                        'declaration_bytes_sha256': declaration_pin, 'response_sha256': report[response.PIN],
                        'raw_response_byte_count': len(raw), 'claim_count': report['claim_count'],
                        'citation_count': report['citation_count'],
                        'response_state_counts': report['state_counts'], 'files': artifacts,
                        'human_review_completed': False})
    original_items = sum(row['supplemented_packet_item_count'] for row in manifest['jobs'])
    require(item_count == sum(states.values()) and len(entries) == manifest['job_count'],
            'Exact returned item state denominator differs')
    result = {'format': FORMAT, 'handoff_sha256': expected, 'original_job_count': len(entries),
              'retained_return_count': len(parsed), 'missing_return_count': len(entries) - len(parsed),
              'original_supplemented_item_occurrence_count': original_items,
              'retained_supplemented_item_occurrence_count': item_count,
              'missing_supplemented_item_occurrence_count': original_items - item_count,
              'response_state_counts': {state: states[state] for state in response.STATES},
              'claim_count': claim_count, 'citation_count': citation_count,
              'raw_response_byte_count': raw_count, 'payload_byte_count': sum(map(len, files.values())),
              'max_total_bytes': limit, 'jobs': entries,
              'all_returned_proposal_text_untrusted': True,
              'all_jobs_have_retained_returns': len(entries) == len(parsed),
              'raw_response_bytes_retained': True, 'canonical_declaration_and_response_retained': True,
              **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    limits[RECEIPT] = MAX_RECEIPT_BYTES
    require(len(files[RECEIPT]) <= MAX_RECEIPT_BYTES and sum(map(len, files.values())) <= limit,
            'Private handoff return package exceeds explicit byte budget')
    return files, limits, result


def validate(manifest, expected_handoff, pairs, returns, maximum, result, expected):
    require(matrix.pin(expected) and result.get(PIN) == expected,
            'Independent exact returned handoff receipt required')
    files, limits, rebuilt = project(manifest, expected_handoff, pairs, returns, maximum)
    require(result == rebuilt, 'Retained handoff return receipt differs from exact reproduction')
    return files, limits
