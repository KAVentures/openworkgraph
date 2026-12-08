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


def retained_roster(manifest, handoff_pin, result, expected):
    """Derive fixed archive paths only after checking the exact receipt identity.

    The caller must still independently reconstruct the result using its
    retained raw responses and the exact original handoff. This function
    cannot establish that the receipt's reported counts are true.
    """
    handoff.expected_names(manifest, handoff_pin)
    matrix.exact(result, ('format', 'handoff_sha256', 'original_job_count', 'retained_return_count',
                          'missing_return_count', 'original_supplemented_item_occurrence_count',
                          'retained_supplemented_item_occurrence_count', 'missing_supplemented_item_occurrence_count',
                          'response_state_counts', 'claim_count', 'citation_count', 'raw_response_byte_count',
                          'payload_byte_count', 'max_total_bytes', 'jobs', 'all_returned_proposal_text_untrusted',
                          'all_jobs_have_retained_returns', 'raw_response_bytes_retained',
                          'canonical_declaration_and_response_retained', *FALSE_FIELDS, PIN))
    require(matrix.pin(expected) and result[PIN] == expected
            and digest({key: value for key, value in result.items() if key != PIN}) == expected
            and result['format'] == FORMAT and result['handoff_sha256'] == handoff_pin
            and len(canonical(result)) <= MAX_RECEIPT_BYTES
            and all(result[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing retained return receipt required')
    limit = matrix.integer(result['max_total_bytes'], MIN_BYTES, MAX_BYTES)
    count = matrix.integer(result['retained_return_count'], 1, manifest['job_count'])
    require(result['original_job_count'] == manifest['job_count']
            and result['missing_return_count'] == manifest['job_count'] - count
            and isinstance(result['jobs'], list) and len(result['jobs']) == manifest['job_count'],
            'Exact retained return roster differs')
    require(result['all_jobs_have_retained_returns'] is (count == manifest['job_count'])
            and result['all_returned_proposal_text_untrusted'] is True
            and result['raw_response_bytes_retained'] is True
            and result['canonical_declaration_and_response_retained'] is True,
            'Retained return receipt has inconsistent authority or custody fields')
    limits = {RECEIPT: MAX_RECEIPT_BYTES}
    selected = []
    raw_pins = set()
    total = 0
    for original, row in zip(manifest['jobs'], result['jobs']):
        matrix.exact(row, ('job_ordinal', 'packet_sha256', 'supplement_sha256',
                           'supplemented_packet_item_count', 'state', 'raw_response_bytes_sha256',
                           'declaration_bytes_sha256', 'response_sha256', 'raw_response_byte_count',
                           'claim_count', 'citation_count', 'response_state_counts', 'files',
                           'human_review_completed'))
        require(all(row[key] == original[key] for key in ('job_ordinal', 'packet_sha256',
                    'supplement_sha256', 'supplemented_packet_item_count'))
                and row['human_review_completed'] is False,
                'Retained return job identity or authority differs')
        ordinal = original['job_ordinal']
        if row['state'] == STATES[0]:
            require(all(row[key] is None for key in ('raw_response_bytes_sha256', 'declaration_bytes_sha256',
                        'response_sha256', 'response_state_counts'))
                    and row['files'] == [] and row['raw_response_byte_count'] == 0
                    and row['claim_count'] == 0 and row['citation_count'] == 0,
                    'Missing return cannot claim retained response artifacts')
            continue
        require(row['state'] == STATES[1]
                and all(matrix.pin(row[key]) for key in ('raw_response_bytes_sha256',
                         'declaration_bytes_sha256', 'response_sha256'))
                and row['raw_response_bytes_sha256'] not in raw_pins,
                'Exact distinct retained response identities required')
        raw_pins.add(row['raw_response_bytes_sha256'])
        selected.append((ordinal, row['raw_response_bytes_sha256']))
        expected_files = ((_name('raw-response', ordinal), raw_response.RAW_LIMIT),
                          (_name('declaration', ordinal), response.MAX_BYTES),
                          (_name('response', ordinal), response.MAX_BYTES))
        require(isinstance(row['files'], list) and len(row['files']) == len(expected_files),
                'Retained response artifact population differs')
        for (name, maximum), entry in zip(expected_files, row['files']):
            matrix.exact(entry, ('name', 'byte_count', 'bytes_sha256'))
            require(entry['name'] == name and matrix.pin(entry['bytes_sha256']),
                    'Unknown retained response artifact identity')
            total += matrix.integer(entry['byte_count'], 1, maximum)
            limits[name] = maximum
        require(row['files'][0]['bytes_sha256'] == row['raw_response_bytes_sha256']
                and row['files'][0]['byte_count'] == row['raw_response_byte_count']
                and row['files'][1]['bytes_sha256'] == row['declaration_bytes_sha256'],
                'Raw or canonical declaration byte identity differs')
    require(len(selected) == count and total == result['payload_byte_count']
            and total + len(canonical(result)) <= limit,
            'Retained response package byte denominator differs')
    return selected, limits


def resume(manifest, handoff_pin, pairs, previous, previous_pin, previous_files,
           new_returns, maximum):
    """Append exact previously missing jobs without reauthoring earlier raw bytes."""
    selected, limits = retained_roster(manifest, handoff_pin, previous, previous_pin)
    require(set(previous_files) == set(limits), 'Exact previous return package required')
    old = [(ordinal, previous_files[_name('raw-response', ordinal)], pin)
           for ordinal, pin in selected]
    rebuilt, rebuilt_limits = validate(manifest, handoff_pin, pairs, old,
                                      previous['max_total_bytes'], previous, previous_pin)
    require(rebuilt == previous_files and rebuilt_limits == limits,
            'Previous return package differs from exact reproduction')
    require(isinstance(new_returns, (list, tuple)) and bool(new_returns),
            'Explicit new returned jobs required')
    prior_ordinals = {ordinal for ordinal, _, _ in old}
    additions = []
    for row in new_returns:
        require(isinstance(row, (tuple, list)) and len(row) == 3,
                'Complete explicit new return required')
        ordinal = matrix.integer(row[0], 1, manifest['job_count'])
        require(ordinal not in prior_ordinals,
                'Previously retained return cannot be replaced')
        additions.append(ordinal)
    require(additions == sorted(set(additions)), 'Distinct new returns must retain manifest ordinal order')
    combined = sorted([*old, *new_returns], key=lambda row: row[0])
    files, next_limits, result = project(manifest, handoff_pin, pairs, combined, maximum)
    for ordinal in prior_ordinals:
        require(result['jobs'][ordinal - 1] == previous['jobs'][ordinal - 1]
                and all(files[_name(kind, ordinal)] == previous_files[_name(kind, ordinal)]
                        for kind in ('raw-response', 'declaration', 'response')),
                'New return package would modify a previously retained response')
    require(result['retained_return_count'] == previous['retained_return_count'] + len(additions)
            and result['missing_return_count'] == previous['missing_return_count'] - len(additions),
            'Resumed return population arithmetic differs')
    return files, next_limits, result
