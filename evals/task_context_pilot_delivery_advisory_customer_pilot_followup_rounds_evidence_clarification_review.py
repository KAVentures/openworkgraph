"""Human-authored, citation-level review of untrusted incremental clarifications.

This model never evaluates the meaning of AI text or decides whether a
citation supports a claim. It records explicitly supplied human declarations
against exact original proposal and citation digests. Source truth, identity,
question resolution and original gate decisions remain unestablished.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as dates
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_drilldown as drill
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-review-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-review.v1'
PIN = 'advisory_customer_pilot_clarification_review_sha256'
STATES = ('unreviewed', 'retain_for_human_inspection', 'request_additional_evidence',
          'dismiss_as_not_useful', 'flag_untrusted_content')
CITATION_STATES = ('unreviewed', 'declared_relevant', 'declared_insufficient',
                   'declared_unrelated', 'cannot_determine')
MAX_BYTES = 16 * 1024 * 1024
MAX_REASON_BYTES = 16 * 1024
MAX_TOTAL_REASON_BYTES = 4 * 1024 * 1024
MAX_ITEMS = 64
MAX_CITATIONS = 256
FALSE_FIELDS = ('reviewer_identity_authenticated', 'reason_truth_verified',
                'citation_relevance_independently_verified', 'proposal_text_verified',
                'source_truth_verified', 'question_answered', 'semantic_correctness_verified',
                'human_disposition_modified', 'original_declaration_modified',
                'original_gate_resolved', 'access_authorized', 'execution_authorized',
                'deployment_approved', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _citation(row):
    matrix.exact(row, ('kind', 'evidence_ref', 'original_observation_kind', 'original_round_ordinal',
                      'private_source_reference_sha256', 'source_snapshot_ordinal', 'source_kind'))
    require(row['kind'] in response.REF_KINDS and matrix.pin(row['evidence_ref']),
            'Exact retained clarification citation identity required')
    if row['kind'] == response.REF_KINDS[0]:
        require(isinstance(row['original_observation_kind'], str)
                and 1 <= len(row['original_observation_kind']) <= 128
                and row['private_source_reference_sha256'] is None
                and row['source_snapshot_ordinal'] is None and row['source_kind'] is None,
                'Original packet citation cannot invent supplemental source identity')
        # Original packet evidence includes observations without a round
        # ordinal, such as the original follow-up item declaration.
        if row['original_round_ordinal'] is not None:
            matrix.integer(row['original_round_ordinal'], 0, 1000000)
    else:
        require(row['original_observation_kind'] is None and row['original_round_ordinal'] is None
                and matrix.pin(row['private_source_reference_sha256'])
                and row['source_kind'] in drill.SOURCE_KINDS,
                'Exact supplemental source citation identity required')
        matrix.integer(row['source_snapshot_ordinal'], 1, 12)
    return row


def _intake(value, expected):
    matrix.exact(value, ('format', 'packet_sha256', 'supplement_sha256', 'source_index_sha256',
                        'selection_sha256', 'response_sha256', 'frozen_inventory_count',
                        'original_packet_item_count', 'original_packet_unselected_inventory_count',
                        'supplemented_packet_item_count', 'state_counts', 'claim_kind_counts',
                        'citation_kind_counts', 'claim_count', 'citation_count', 'items',
                        'all_proposal_text_untrusted', 'human_review_required', *response.FALSE_FIELDS, intake.PIN))
    require(value['format'] == intake.FORMAT and matrix.pin(expected) and value[intake.PIN] == expected
            and digest({key: row for key, row in value.items() if key != intake.PIN}) == expected
            and all(value[key] is False for key in response.FALSE_FIELDS)
            and value['all_proposal_text_untrusted'] is True and value['human_review_required'] is True
            and len(canonical(value)) <= intake.MAX_BYTES,
            'Exact nonauthorizing retained clarification intake required')
    for key in ('packet_sha256', 'supplement_sha256', 'source_index_sha256', 'selection_sha256', 'response_sha256'):
        require(matrix.pin(value[key]), 'Exact clarification source digests required')
    n = matrix.integer(value['original_packet_item_count'], 1, MAX_ITEMS)
    total = matrix.integer(value['frozen_inventory_count'], n, 4096)
    require(value['original_packet_unselected_inventory_count'] == total - n,
            'Original packet frozen inventory denominator differs')
    selected = matrix.integer(value['supplemented_packet_item_count'], 1, n)
    items = value['items']
    require(isinstance(items, list) and len(items) == n, 'Exact clarification item population required')
    ids, refs, claims_seen = set(), set(), set()
    states, kinds, citations = Counter(), Counter(), Counter()
    original = []
    for item in items:
        matrix.exact(item, ('item_id', 'item_ref', 'response_state', 'claim_count', 'claims',
                            'original_item_retained', 'human_disposition_modified',
                            'original_gate_resolved', 'action_authorized'))
        ident, ref, state = item['item_id'], item['item_ref'], item['response_state']
        require(matrix.pin(ident) and ident not in ids and matrix.pin(ref) and ref not in refs
                and state in intake.STATES and item['original_item_retained'] is True
                and all(item[key] is False for key in ('human_disposition_modified', 'original_gate_resolved',
                                                       'action_authorized')),
                'Exact original clarification item identity or authority differs')
        ids.add(ident)
        refs.add(ref)
        states[state] += 1
        claims = item['claims']
        require(isinstance(claims, list) and len(claims) == item['claim_count']
                and (not claims if state in intake.STATES[:2] else 1 <= len(claims) <= response.MAX_CLAIMS),
                'Clarification claim population differs from item state')
        for claim in claims:
            matrix.exact(claim, ('claim_sha256', 'kind', 'text', 'source_citations',
                                 'proposal_text_untrusted', 'human_review_required',
                                 'question_answered', 'action_authorized'))
            pin, kind = claim['claim_sha256'], claim['kind']
            require(matrix.pin(pin) and pin not in claims_seen and kind in response.CLAIM_KINDS
                    and claim['proposal_text_untrusted'] is True and claim['human_review_required'] is True
                    and claim['question_answered'] is False and claim['action_authorized'] is False,
                    'Exact untrusted original claim required')
            require(state != 'additional_evidence_needed' or kind in response.CLAIM_KINDS[2:],
                    'Additional-evidence proposal category differs')
            response._text(claim['text'])
            roster = claim['source_citations']
            require(isinstance(roster, list) and 1 <= len(roster) <= MAX_CITATIONS,
                    'Bounded original citation population required')
            for citation in roster:
                _citation(citation)
            pairs = [(row['kind'], row['evidence_ref']) for row in roster]
            require(len(pairs) == len(set(pairs))
                    and [response.REF_KINDS.index(k) for k, _ in pairs] ==
                        sorted(response.REF_KINDS.index(k) for k, _ in pairs)
                    and any(k == response.REF_KINDS[1] for k, _ in pairs),
                    'Exact distinct ordered citation roster differs')
            require(kind != response.CLAIM_KINDS[1] or len(pairs) >= 2,
                    'Change proposal must cite at least two retained observations')
            citations.update(k for k, _ in pairs)
            claims_seen.add(pin)
            kinds[kind] += 1
            original.append((item, claim))
    require(states[intake.STATES[0]] == n - selected
            and value['state_counts'] == {key: states[key] for key in intake.STATES}
            and value['claim_kind_counts'] == {key: kinds[key] for key in response.CLAIM_KINDS}
            and value['citation_kind_counts'] == {key: citations[key] for key in response.REF_KINDS}
            and value['claim_count'] == len(original)
            and value['citation_count'] == sum(citations.values()),
            'Retained clarification count arithmetic differs')
    return original


def _blank(item, claim):
    return {'claim_sha256': claim['claim_sha256'], 'original_claim_row_sha256': digest(claim),
            'item_id': item['item_id'], 'state': STATES[0], 'reason_bytes_sha256': None,
            'citations': [{'citation_row_sha256': digest(row), 'state': CITATION_STATES[0]}
                          for row in claim['source_citations']]}


def template(value, expected, review_id, reviewer_label, declared_date):
    original = _intake(value, expected)
    matrix.label(review_id)
    matrix.label(reviewer_label)
    dates._date(declared_date)
    return {'format': SPEC, 'clarification_intake_sha256': expected, 'review_id': review_id,
            'reviewer_label': reviewer_label, 'declared_review_date': declared_date,
            'claims': [_blank(item, claim) for item, claim in original]}


def validate_declaration(value, expected, declared, declared_pin):
    original = _intake(value, expected)
    matrix.exact(declared, ('format', 'clarification_intake_sha256', 'review_id', 'reviewer_label',
                           'declared_review_date', 'claims'))
    require(declared['format'] == SPEC and declared['clarification_intake_sha256'] == expected
            and matrix.pin(declared_pin) and digest(declared) == declared_pin
            and len(canonical(declared)) <= MAX_BYTES, 'Independent exact clarification review declaration required')
    matrix.label(declared['review_id'])
    matrix.label(declared['reviewer_label'])
    dates._date(declared['declared_review_date'])
    rows = declared['claims']
    require(isinstance(rows, list) and len(rows) == len(original),
            'Every original untrusted claim requires an explicit review state')
    for row, (item, claim) in zip(rows, original):
        start = _blank(item, claim)
        matrix.exact(row, tuple(start))
        require(all(row[key] == start[key] for key in ('claim_sha256', 'original_claim_row_sha256', 'item_id'))
                and row['state'] in STATES, 'Original exact clarification claim identity differs')
        citations = row['citations']
        require(isinstance(citations, list) and len(citations) == len(start['citations']),
                'Every original citation requires an explicit human review state')
        for actual, expected_citation in zip(citations, start['citations']):
            matrix.exact(actual, ('citation_row_sha256', 'state'))
            require(actual['citation_row_sha256'] == expected_citation['citation_row_sha256']
                    and actual['state'] in CITATION_STATES, 'Original citation identity or state differs')
        if row['state'] == STATES[0]:
            require(row == start, 'Unreviewed claim cannot carry human reasons or citation dispositions')
        else:
            require(matrix.pin(row['reason_bytes_sha256'])
                    and all(citation['state'] != CITATION_STATES[0] for citation in citations),
                    'Human disposition requires explicit reason and every citation disposition')
    return original


def reasons_required(declared):
    return {row['reason_bytes_sha256'] for row in declared['claims'] if row['state'] != STATES[0]}


def reason_sizes(declared, reasons):
    require(isinstance(reasons, dict) and set(reasons) == reasons_required(declared),
            'Complete exact private clarification reason bytes required')
    sizes = {}
    for pin, raw in reasons.items():
        require(matrix.pin(pin) and type(raw) is bytes and 1 <= len(raw) <= MAX_REASON_BYTES
                and sha256(raw).hexdigest() == pin and bool(raw.decode('utf-8', errors='strict').strip()),
                'Exact nonempty private UTF-8 clarification reason required')
        sizes[pin] = len(raw)
    require(sum(sizes.values()) <= MAX_TOTAL_REASON_BYTES, 'Private clarification reason byte budget exceeded')
    return sizes


def apply_decisions(value, expected, base, base_pin, changes):
    validate_declaration(value, expected, base, base_pin)
    require(isinstance(changes, list) and 1 <= len(changes) <= len(base['claims']),
            'Explicit bounded clarification amendments required')
    for change in changes:
        matrix.exact(change, ('claim_sha256', 'previous_declaration_row_sha256',
                             'state', 'reason_bytes_sha256', 'citations'))
    ids = [row['claim_sha256'] for row in changes]
    by_pin = {row['claim_sha256']: row for row in changes}
    require(len(ids) == len(by_pin)
            and ids == [row['claim_sha256'] for row in base['claims'] if row['claim_sha256'] in by_pin],
            'Distinct explicit amendments must retain original claim order')
    result = deepcopy(base)
    for row in result['claims']:
        change = by_pin.get(row['claim_sha256'])
        if change is None:
            continue
        require(digest(row) == change['previous_declaration_row_sha256']
                and row['state'] == STATES[0] and change['state'] != STATES[0],
                'Only an exact previously unreviewed claim may be amended')
        for key in ('state', 'reason_bytes_sha256', 'citations'):
            row[key] = deepcopy(change[key])
    validate_declaration(value, expected, result, digest(result))
    return result


def _counts(counter, roster):
    return {key: counter[key] for key in roster}


def project(value, expected, declared, declared_pin, reasons):
    original = validate_declaration(value, expected, declared, declared_pin)
    sizes = reason_sizes(declared, reasons)
    used = Counter(row['reason_bytes_sha256'] for row in declared['claims'] if row['state'] != STATES[0])
    by_claim = {}
    for (item, claim), row in zip(original, declared['claims']):
        pin = row['reason_bytes_sha256']
        citations = [{'citation_row_sha256': digest(source), 'kind': source['kind'],
                      'evidence_ref': source['evidence_ref'],
                      'private_source_reference_sha256': source['private_source_reference_sha256'],
                      'source_snapshot_ordinal': source['source_snapshot_ordinal'],
                      'declared_state': decision['state'], 'relevance_independently_verified': False}
                     for source, decision in zip(claim['source_citations'], row['citations'])]
        by_claim[claim['claim_sha256']] = {'claim_sha256': claim['claim_sha256'],
            'original_claim_row_sha256': digest(claim), 'kind': claim['kind'],
            'declared_state': row['state'], 'reason_bytes_sha256': pin,
            'reason_byte_count': sizes[pin] if pin is not None else None,
            'reason_digest_reused': used[pin] > 1 if pin is not None else False,
            'citation_count': len(citations), 'citations': citations,
            'proposal_text_untrusted': True, 'question_answered': False,
            'original_gate_resolved': False, 'action_authorized': False}
    items = []
    states, citation_states = Counter(), Counter()
    for item in value['items']:
        claims = [by_claim[row['claim_sha256']] for row in item['claims']]
        counts = Counter(row['declared_state'] for row in claims)
        local_citations = Counter(citation['declared_state'] for row in claims for citation in row['citations'])
        states.update(counts)
        citation_states.update(local_citations)
        items.append({'item_id': item['item_id'], 'item_ref': item['item_ref'],
                      'response_state': item['response_state'], 'claim_count': len(claims),
                      'claim_state_counts': _counts(counts, STATES),
                      'citation_count': sum(local_citations.values()),
                      'citation_state_counts': _counts(local_citations, CITATION_STATES),
                      'claims': claims, 'all_proposed_claims_have_dispositions': bool(claims) and not counts[STATES[0]],
                      'original_item_retained': True, 'question_answered': False,
                      'original_gate_resolved': False, 'action_authorized': False})
    result = {'format': FORMAT, 'clarification_intake_sha256': expected,
              'packet_sha256': value['packet_sha256'], 'supplement_sha256': value['supplement_sha256'],
              'response_sha256': value['response_sha256'], 'source_index_sha256': value['source_index_sha256'],
              'declaration_bytes_sha256': declared_pin, 'declared_review_date': declared['declared_review_date'],
              'frozen_inventory_count': value['frozen_inventory_count'],
              'original_packet_item_count': value['original_packet_item_count'],
              'original_packet_unselected_inventory_count': value['original_packet_unselected_inventory_count'],
              'supplemented_packet_item_count': value['supplemented_packet_item_count'],
              'response_state_counts': deepcopy(value['state_counts']), 'claim_count': value['claim_count'],
              'citation_count': value['citation_count'], 'claim_state_counts': _counts(states, STATES),
              'citation_state_counts': _counts(citation_states, CITATION_STATES),
              'claims_with_dispositions_count': value['claim_count'] - states[STATES[0]],
              'citations_with_dispositions_count': value['citation_count'] - citation_states[CITATION_STATES[0]],
              'all_proposed_claims_have_dispositions': bool(by_claim) and not states[STATES[0]],
              'unique_reason_count': len(sizes), 'reason_bytes_total': sum(sizes.values()),
              'reused_reason_digest_count': sum(count > 1 for count in used.values()),
              'items': items, 'proposal_text_included': False, 'reason_text_included': False,
              'all_proposal_text_untrusted': True, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private clarification review exceeds byte budget')
    return result


def validate_report(value, expected, declared, declared_pin, reasons, report, report_pin):
    require(matrix.pin(report_pin) and report.get(PIN) == report_pin
            and project(value, expected, declared, declared_pin, reasons) == report,
            'Exact retained clarification review differs from source reproduction')
    return report


def worklist(value, expected, declared, declared_pin):
    original = validate_declaration(value, expected, declared, declared_pin)
    return {'clarification_intake_sha256': expected, 'declaration_bytes_sha256': declared_pin,
            'frozen_inventory_count': value['frozen_inventory_count'], 'claim_count': value['claim_count'],
            'citation_count': value['citation_count'],
            'rows': [{'item_id': item['item_id'], 'claim_sha256': claim['claim_sha256'],
                      'kind': claim['kind'], 'text': claim['text'],
                      'previous_declaration_row_sha256': digest(row), 'declared_state': row['state'],
                      'citations': [{**deepcopy(source), 'citation_row_sha256': digest(source),
                                     'declared_state': decision['state']}
                                    for source, decision in zip(claim['source_citations'], row['citations'])],
                      'proposal_text_untrusted': True, 'action_authorized': False}
                     for (item, claim), row in zip(original, declared['claims'])],
            'original_gate_resolved': False, 'execution_authorized': False}
