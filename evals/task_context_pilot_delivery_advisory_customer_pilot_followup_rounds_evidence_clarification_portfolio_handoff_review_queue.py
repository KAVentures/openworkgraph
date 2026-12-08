"""Bridge exact retained external returns to private human review.

The portable receipt never identifies the private source selection.
Match each job to a source-reproduced portfolio supplement by its
exact digest and packet bytes. No semantic matching, approval or
transfer of earlier human dispositions is allowed.

Preparation, a retained untrusted response, and an independently
retained reviewed session are distinct stages. This projection does
not infer that a missing return was never transmitted.
"""
from collections import Counter
import json

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence as evidence
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_supplement as supplement
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_response as response
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_source_index as index
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns as returns
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-review-queue.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_review_queue_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-review-selection.v1'
MAX_BYTES = 8 * 1024 * 1024
MAX_SPEC_BYTES = 128 * 1024
STATES = ('missing_return', 'ready_for_human_review', 'retained_session_matches_return',
          'retained_session_without_archived_return', 'retained_session_response_differs')
FALSE_FIELDS = ('transmission_verified', 'recipient_authenticated', 'source_truth_verified',
                'response_text_verified', 'human_review_automatically_performed',
                'prior_human_review_transferred', 'coverage_modified',
                'question_answered', 'original_gate_resolved', 'execution_authorized',
                'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(report, expected_portfolio, products, packets, material, requested,
             manifest, expected_handoff, pairs, archive, expected_archive, archived_files):
    require(matrix.pin(expected_portfolio) and report.get(portfolio.PIN) == expected_portfolio
            and report.get('format') == portfolio.FORMAT
            and digest({key: value for key, value in report.items() if key != portfolio.PIN}) == expected_portfolio
            and all(report.get(key) is False for key in ('question_answered', 'source_truth_verified',
                                                        'execution_authorized', 'external_distribution_authorized')),
            'Exact nonauthorizing source-reproduced portfolio required')
    handoff.expected_names(manifest, expected_handoff)
    _, rebuilt_manifest = handoff.assemble(pairs, manifest['context_mode'], manifest['disclosure_mode'],
                                           manifest['max_total_bytes'])
    require(rebuilt_manifest == manifest, 'Exact original portable handoff differs')
    selected, limits = returns.retained_roster(manifest, expected_handoff, archive, expected_archive)
    require(set(archived_files) == set(limits), 'Exact original return archive population required')
    raw_returns = [(ordinal, archived_files[returns._name('raw-response', ordinal)], pin)
                   for ordinal, pin in selected]
    rebuilt_files, rebuilt_limits = returns.validate(
        manifest, expected_handoff, pairs, raw_returns, archive['max_total_bytes'], archive, expected_archive)
    require(rebuilt_files == archived_files and rebuilt_limits == limits,
            'Original archive differs from raw response reproduction')
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_question_drilldown_operator as questionop
    require(isinstance(material, (list, tuple)) and len(material) == 6
            and report['question_drilldown_sha256'] == requested[questionop.PIN],
            'Exact original batch and human request context required')
    # The source-reproduced caller provides the original batch and drilldown.
    # Intake independently verifies each exact selected private membership.
    plan = material[-2]
    by_packet = {entry['packet_sha256']: entry for entry in plan['packets']}
    source_index = requested['source_index']
    require(source_index['followup_sha256'] == plan['followup_sha256']
            and source_index['frozen_inventory_count'] == report['frozen_inventory_count'],
            'Original retained source index differs from portfolio inventory')
    by_supplement = {}
    for plan_row in report['plans']:
        for row in plan_row['supplements']:
            pin = row['supplement_sha256']
            require(pin not in by_supplement, 'Repeated prepared supplement in private portfolio')
            by_supplement[pin] = (plan_row, row)
    require(set(by_supplement) == set(products), 'Exact private prepared product roster differs')
    queue_rows, payloads = [], {}
    counts = Counter()
    seen = set()
    for job, (packet, extra), returned in zip(manifest['jobs'], pairs, archive['jobs']):
        ordinal, pin = job['job_ordinal'], job['supplement_sha256']
        require(pin in by_supplement and pin not in seen,
                'Portable job is not a distinct prepared supplement in this portfolio')
        seen.add(pin)
        plan_row, prepared = by_supplement[pin]
        plan_ordinal, prepared_row, selection, private_extra = products[pin]
        packet_pin = job['packet_sha256']
        require(plan_ordinal == plan_row['plan_ordinal']
                and prepared_row['ordinal'] == prepared['continuation_ordinal']
                and prepared_row['selection_bytes_sha256'] == prepared['selection_bytes_sha256']
                and digest(selection) == prepared['selection_bytes_sha256']
                and private_extra == extra and private_extra[supplement.PIN] == pin
                and packet_pin == prepared['packet_sha256'] and packet_pin in packets and packet_pin in by_packet
                and packets[packet_pin] == packet and packet[evidence.PIN] == packet_pin
                and returned['job_ordinal'] == ordinal and returned['supplement_sha256'] == pin,
                'Portable job differs from exact original private preparation')
        completion = prepared['retained_session']
        pending = prepared['state'] == portfolio.STATES[0]
        require(pending is (completion is None), 'Prepared portfolio session state differs')
        present = returned['state'] == returns.STATES[1]
        value = None
        if present:
            raw = archived_files[returns._name('response', ordinal)]
            # The archive has already reproduced this exact canonical report.
            reviewed_response = json.loads(raw)
            value = intake.project(packet, packet_pin, source_index, source_index[index.PIN],
                                   by_packet[packet_pin]['mapping'], selection, digest(selection),
                                   extra, pin, reviewed_response, returned['response_sha256'])
            require(value['claim_count'] == returned['claim_count']
                    and value['citation_count'] == returned['citation_count'],
                    'Private intake differs from retained untrusted response counts')
        if pending:
            state = STATES[1] if present else STATES[0]
        elif not present:
            state = STATES[3]
        elif (completion['response_sha256'] == returned['response_sha256']
              and completion['clarification_intake_sha256'] == value[intake.PIN]):
            state = STATES[2]
        else:
            state = STATES[4]
        counts[state] += 1
        row = {'job_ordinal': ordinal, 'plan_ordinal': plan_ordinal,
               'continuation_ordinal': prepared['continuation_ordinal'],
               'packet_sha256': packet_pin, 'supplement_sha256': pin,
               'selection_bytes_sha256': digest(selection),
               'state': state, 'archived_return_present': present,
               'raw_response_bytes_sha256': returned['raw_response_bytes_sha256'],
               'archived_response_sha256': returned['response_sha256'],
               'clarification_intake_sha256': value[intake.PIN] if value is not None else None,
               'claim_count': returned['claim_count'], 'citation_count': returned['citation_count'],
               'selected_source_membership_count': prepared['selected_source_membership_count'],
               'retained_session_ordinal': completion['combined_session_ordinal'] if completion else None,
               'retained_session_response_sha256': completion['response_sha256'] if completion else None,
               'retained_session_review_sha256': completion['clarification_review_sha256'] if completion else None,
               'fresh_human_review_preparation_available': state == STATES[1],
               'question_answered': False, 'execution_authorized': False}
        queue_rows.append(row)
        if state == STATES[1]:
            payloads[ordinal] = (selection, extra, reviewed_response, value)
    require(len(queue_rows) == manifest['job_count']
            and sum(counts.values()) == manifest['job_count']
            and sum(row['archived_return_present'] for row in queue_rows) == archive['retained_return_count']
            and sum(row['claim_count'] for row in queue_rows) == archive['claim_count']
            and sum(row['citation_count'] for row in queue_rows) == archive['citation_count'],
            'Review queue denominator differs from original handoff and return archive')
    result = {'format': FORMAT, 'portfolio_sha256': expected_portfolio,
              'baseline_coverage_sha256': report['baseline_coverage_sha256'],
              'current_coverage_sha256': report['current_coverage_sha256'],
              'question_drilldown_sha256': report['question_drilldown_sha256'],
              'handoff_sha256': expected_handoff, 'return_archive_sha256': expected_archive,
              'frozen_inventory_count': report['frozen_inventory_count'],
              'original_job_count': len(queue_rows),
              'archived_return_count': archive['retained_return_count'],
              'state_counts': {state: counts[state] for state in STATES},
              'ready_for_human_review_count': counts[STATES[1]],
              'ready_claim_count': sum(row['claim_count'] for row in queue_rows if row['state'] == STATES[1]),
              'ready_citation_count': sum(row['citation_count'] for row in queue_rows if row['state'] == STATES[1]),
              'conflicting_retained_response_count': counts[STATES[4]],
              'all_returned_proposal_text_untrusted': True,
              'private_stable_identifiers_included': True, 'proposal_text_included': False,
              'human_reason_text_included': False, 'local_source_paths_included': False,
              'jobs': queue_rows, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review queue exceeds byte budget')
    return result, payloads


def project(*args):
    return _context(*args)[0]


def validate_report(args, result, expected):
    require(matrix.pin(expected) and result.get(PIN) == expected and project(*args) == result,
            'Exact retained handoff review queue differs from reproduction')
    return result


def selection(result, expected, choices):
    """Explicit fresh reviewer metadata for each selected ready queue row."""
    require(matrix.pin(expected) and result.get(PIN) == expected
            and digest({key: value for key, value in result.items() if key != PIN}) == expected,
            'Independent exact review queue digest required')
    require(isinstance(choices, (list, tuple)) and 1 <= len(choices) <= result['ready_for_human_review_count'],
            'Explicit bounded ready job selection required')
    rows = []
    order, review_ids = [], set()
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == 5,
                'Complete job, queue row, review ID, reviewer label and date required')
        ordinal, row_pin, review_id, reviewer_label, declared_date = choice
        ordinal = matrix.integer(ordinal, 1, result['original_job_count'])
        row = result['jobs'][ordinal - 1]
        require(row['state'] == STATES[1] and matrix.pin(row_pin) and digest(row) == row_pin,
                'Selected review queue row changed or is not ready')
        matrix.label(review_id)
        matrix.label(reviewer_label)
        require(review_id not in review_ids, 'Fresh review IDs must be distinct in one package')
        review_ids.add(review_id)
        order.append(ordinal)
        rows.append({'job_ordinal': ordinal, 'queue_row_sha256': row_pin, 'review_id': review_id,
                     'reviewer_label': reviewer_label, 'declared_review_date': declared_date})
    require(order == sorted(set(order)), 'Selected review jobs must retain distinct manifest order')
    result = {'format': SPEC, 'review_queue_sha256': expected, 'jobs': rows}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private review selection exceeds byte limit')
    return result


def validate_selection(result, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'review_queue_sha256', 'jobs'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact review selection required')
    rows = spec['jobs']
    require(isinstance(rows, list), 'Explicit review job roster required')
    choices = []
    for row in rows:
        matrix.exact(row, ('job_ordinal', 'queue_row_sha256', 'review_id', 'reviewer_label', 'declared_review_date'))
        choices.append(tuple(row[key] for key in ('job_ordinal', 'queue_row_sha256', 'review_id',
                                                  'reviewer_label', 'declared_review_date')))
    require(selection(result, expected, choices) == spec, 'Exact retained review selection differs')
    return spec


def templates(result, expected, payloads, spec, spec_pin):
    validate_selection(result, expected, spec, spec_pin)
    prepared = []
    for row in spec['jobs']:
        ordinal = row['job_ordinal']
        require(ordinal in payloads, 'Exact ready source-bound intake missing')
        selection_value, extra, response_value, value = payloads[ordinal]
        blank = review.template(value, value[intake.PIN], row['review_id'],
                                row['reviewer_label'], row['declared_review_date'])
        review.validate_declaration(value, value[intake.PIN], blank, digest(blank))
        require(all(claim['state'] == review.STATES[0]
                    and claim['reason_bytes_sha256'] is None
                    and all(citation['state'] == review.CITATION_STATES[0] for citation in claim['citations'])
                    for claim in blank['claims']),
                'Fresh declaration must not carry a previous human disposition')
        prepared.append((ordinal, selection_value, extra, response_value, value, blank))
    return prepared
