"""Private progress accounting for an exact prepared human review package.

The immutable prepared package supplies the original intake and blank
declaration for every selected job. Independently retained human review
declarations and exact private reason bytes are optional per job. This
report counts declared dispositions, not verified meaning, approvals or
completion of the original evidence request.

A missing binding is not evidence that no review happened elsewhere.
A zero-claim response remains distinct from a reviewed claim population.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_supplement_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue as queue
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-review-progress.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_review_progress_sha256'
MAX_BYTES = 16 * 1024 * 1024
STATES = ('no_retained_review_supplied', 'retained_zero_claim_review',
          'retained_all_unreviewed', 'retained_partial_dispositions',
          'retained_all_dispositions')
FALSE_FIELDS = ('human_review_automatically_performed', 'reviewer_identity_authenticated',
                'reason_truth_verified', 'citation_relevance_independently_verified',
                'proposal_text_verified', 'source_truth_verified', 'semantic_correctness_verified',
                'coverage_modified', 'question_answered', 'original_gate_resolved',
                'execution_authorized', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _count_dispositions(report, states, kind):
    total = report[kind + '_count']
    by_state = report[kind + '_state_counts']
    matrix.exact(by_state, states)
    require(sum(matrix.integer(count, 0, total) for count in by_state.values()) == total
            and report[kind + 's_with_dispositions_count'] == total - by_state[states[0]],
            'Retained declared disposition denominator differs')
    return total, by_state[states[0]]


@replay.unchanged_sources
def _review(prepared, entry):
    ordinal, _, _, _, value, blank = prepared
    require(isinstance(entry, (tuple, list)) and len(entry) == 5,
            'Explicit job, human declaration, declaration digest, reasons and review digest required')
    number, declared, declared_pin, reasons, expected = entry
    require(number == ordinal and matrix.pin(expected),
            'Exact retained human review job binding required')
    # Preserve the explicitly supplied assignment and review date.
    # A different reviewer or date needs a fresh review selection.
    require(all(declared.get(key) == blank[key] for key in
                ('review_id', 'reviewer_label', 'declared_review_date', 'clarification_intake_sha256')),
            'Retained human declaration differs from the original prepared assignment')
    result = review.project(value, value[intake.PIN], declared, declared_pin, reasons)
    require(result[review.PIN] == expected, 'Independent exact retained human review differs')
    return result


def _row(prepared, source, entry):
    ordinal, _, _, _, value, blank = prepared
    claims, citations = value['claim_count'], value['citation_count']
    report = _review(prepared, entry) if entry is not None else None
    if report is None:
        state = STATES[0]
        claim_states = dict.fromkeys(review.STATES, 0)
        citation_states = dict.fromkeys(review.CITATION_STATES, 0)
        claim_states[review.STATES[0]], citation_states[review.CITATION_STATES[0]] = claims, citations
        unreviewed_claims, unreviewed_citations = claims, citations
        rows = []
        # The exact blank declaration contains only the original row identities.
        for claim in blank['claims']:
            rows.append({'claim_sha256': claim['claim_sha256'], 'item_id': claim['item_id'],
                         'original_claim_row_sha256': claim['original_claim_row_sha256'],
                         'declared_state': review.STATES[0],
                         'citation_count': len(claim['citations']),
                         'unreviewed_citation_count': len(claim['citations']),
                         'human_declaration_row_supplied': False})
    else:
        _, unreviewed_claims = _count_dispositions(report, review.STATES, 'claim')
        _, unreviewed_citations = _count_dispositions(report, review.CITATION_STATES, 'citation')
        require(report['claim_count'] == claims and report['citation_count'] == citations,
                'Retained review differs from exact original claim and citation populations')
        claim_states, citation_states = report['claim_state_counts'], report['citation_state_counts']
        if not claims:
            state = STATES[1]
        elif unreviewed_claims == claims and unreviewed_citations == citations:
            state = STATES[2]
        elif unreviewed_claims or unreviewed_citations:
            state = STATES[3]
        else:
            state = STATES[4]
        rows = [{'claim_sha256': claim['claim_sha256'], 'item_id': item['item_id'],
                 'original_claim_row_sha256': claim['original_claim_row_sha256'],
                 'declared_state': claim['declared_state'], 'citation_count': claim['citation_count'],
                 'unreviewed_citation_count': sum(citation['declared_state'] == review.CITATION_STATES[0]
                                                  for citation in claim['citations']),
                 'human_declaration_row_supplied': True}
                for item in report['items'] for claim in item['claims']]
    require(len(rows) == claims and sum(row['citation_count'] for row in rows) == citations
            and sum(row['unreviewed_citation_count'] for row in rows) == unreviewed_citations,
            'Prepared human review claim or citation roster differs')
    return {'job_ordinal': ordinal, 'packet_sha256': source['packet_sha256'],
            'supplement_sha256': source['supplement_sha256'],
            'clarification_intake_sha256': value[intake.PIN],
            'session_bytes_sha256': source['session_bytes_sha256'],
            'blank_review_bytes_sha256': source['blank_review_bytes_sha256'],
            'state': state, 'retained_review_supplied': report is not None,
            'human_declaration_bytes_sha256': report['declaration_bytes_sha256'] if report else None,
            'clarification_review_sha256': report[review.PIN] if report else None,
            'claim_count': claims, 'citation_count': citations,
            'unreviewed_claim_count': unreviewed_claims,
            'unreviewed_citation_count': unreviewed_citations,
            'claim_state_counts': deepcopy(claim_states), 'citation_state_counts': deepcopy(citation_states),
            'claims_with_dispositions_count': claims - unreviewed_claims,
            'citations_with_dispositions_count': citations - unreviewed_citations,
            'unique_reason_count': report['unique_reason_count'] if report else 0,
            'reason_bytes_total': report['reason_bytes_total'] if report else 0,
            'all_nonempty_claim_and_citation_dispositions_declared': state == STATES[4],
            'trace_authoring_inputs_available': report is not None,
            'claim_rows': rows, 'question_answered': False,
            'original_gate_resolved': False, 'execution_authorized': False}


def project(prepared, receipt, package_pin, bindings):
    # The source-bound operator independently reproduces the package before
    # calling this projection; these checks only bind its selected roster.
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator as package

    require(matrix.pin(package_pin) and receipt.get(package.PIN) == package_pin
            and receipt.get('format') == package.FORMAT
            and digest({key: value for key, value in receipt.items() if key != package.PIN}) == package_pin
            and receipt['human_review_completed'] is False
            and receipt['coverage_modified'] is False,
            'Independent exact immutable prepared review package required')
    require(isinstance(prepared, list) and len(prepared) == receipt['selected_job_count']
            and [row[0] for row in prepared] == [row['job_ordinal'] for row in receipt['jobs']],
            'Exact prepared review job population differs')
    require(isinstance(bindings, (list, tuple)) and len(bindings) <= len(prepared),
            'Explicit bounded retained human review bindings required')
    supplied = {}
    for entry in bindings:
        require(isinstance(entry, (tuple, list)) and len(entry) == 5,
                'Complete explicit retained human review binding required')
        ordinal = matrix.integer(entry[0], 1, receipt['original_job_count'])
        require(ordinal not in supplied, 'Repeated retained review job binding')
        supplied[ordinal] = entry
    require(list(supplied) == sorted(supplied)
            and set(supplied) <= {row[0] for row in prepared},
            'Retained review jobs must be selected and retain manifest order')
    rows = []
    states, claim_states, citation_states = Counter(), Counter(), Counter()
    for source, original in zip(receipt['jobs'], prepared):
        ordinal, _, _, _, value, blank = original
        require(source['job_ordinal'] == ordinal
                and source['clarification_intake_sha256'] == value[intake.PIN]
                and source['blank_review_bytes_sha256'] == digest(blank)
                and source['claim_count'] == value['claim_count']
                and source['citation_count'] == value['citation_count'],
                'Prepared review artifact roster differs')
        row = _row(original, source, supplied.get(ordinal))
        rows.append(row)
        states[row['state']] += 1
        claim_states.update(row['claim_state_counts'])
        citation_states.update(row['citation_state_counts'])
    claims = sum(row['claim_count'] for row in rows)
    citations = sum(row['citation_count'] for row in rows)
    require(claims == receipt['selected_claim_count'] == sum(claim_states.values())
            and citations == receipt['selected_citation_count'] == sum(citation_states.values())
            and len(supplied) == sum(row['retained_review_supplied'] for row in rows),
            'Aggregate human review disposition denominator differs')
    result = {'format': FORMAT, 'prepared_review_package_sha256': package_pin,
              'review_queue_sha256': receipt['review_queue_sha256'],
              'portfolio_sha256_at_preparation': receipt['portfolio_sha256'],
              'handoff_sha256': receipt['handoff_sha256'], 'return_archive_sha256': receipt['return_archive_sha256'],
              'original_job_count': receipt['original_job_count'],
              'prepared_job_count': len(rows), 'retained_review_job_count': len(supplied),
              'jobs_without_retained_review_binding_count': len(rows) - len(supplied),
              'job_state_counts': {state: states[state] for state in STATES},
              'claim_count': claims, 'citation_count': citations,
              'claim_state_counts': {state: claim_states[state] for state in review.STATES},
              'citation_state_counts': {state: citation_states[state] for state in review.CITATION_STATES},
              'unreviewed_claim_count': claim_states[review.STATES[0]],
              'unreviewed_citation_count': citation_states[review.CITATION_STATES[0]],
              'claims_with_dispositions_count': claims - claim_states[review.STATES[0]],
              'citations_with_dispositions_count': citations - citation_states[review.CITATION_STATES[0]],
              'trace_authoring_inputs_available_count': len(supplied),
              'nonempty_jobs_with_all_dispositions_declared_count': states[STATES[4]],
              'retained_zero_claim_review_count': states[STATES[1]],
              'jobs': rows, 'private_stable_identifiers_included': True,
              'proposal_text_included': False, 'reason_text_included': False,
              'source_paths_included': False, **dict.fromkeys(FALSE_FIELDS, False)}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review progress exceeds byte budget')
    return result


def validate_report(prepared, receipt, package_pin, bindings, result, expected):
    require(matrix.pin(expected) and result.get(PIN) == expected
            and project(prepared, receipt, package_pin, bindings) == result,
            'Exact retained review progress differs from reproduction')
    return result
