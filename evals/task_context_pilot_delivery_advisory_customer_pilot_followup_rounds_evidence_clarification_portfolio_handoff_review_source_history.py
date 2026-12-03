"""Exact citation and reason-change history for independently retained review contexts.

The original progress history exposes aggregate citation changes only. This
projection additionally reproduces each supplied human declaration against its
exact clarification intake and private reason bytes, using the existing review
validator. It does not interpret claim text, authenticate reviewers, determine
whether revisions were approved, or verify external source truth.

Absent bindings remain unknown, not unreviewed declarations. No private reason
digest or text, proposal text, file path, or source evidence content is emitted.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history.v1'
PIN = 'advisory_customer_pilot_clarification_source_history_sha256'
PAGE_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-source-history-page.v1'
PAGE_PIN = 'advisory_customer_pilot_clarification_source_history_page_sha256'
MAX_BYTES = 32 * 1024 * 1024
MAX_REVIEW_BYTES = 96 * 1024 * 1024
MAX_PAGE_BYTES = 512 * 1024
MISSING = 'binding_not_supplied'
CITATION_TRANSITIONS = ('unchanged', 'declared_state_changed', 'binding_added',
                        'binding_no_longer_supplied', 'neither_binding_supplied')
REASON_TRANSITIONS = ('both_absent', 'same_retained_reason', 'reason_added',
                      'reason_removed', 'reason_changed', 'not_comparable_missing_binding')
CLAIM_TRANSITIONS = ('unchanged', 'changed', 'binding_added',
                     'binding_no_longer_supplied', 'neither_binding_supplied')
FALSE_FIELDS = ('source_truth_verified', 'reviewer_identity_authenticated',
                'reason_truth_verified', 'citation_relevance_independently_verified',
                'semantic_correctness_verified', 'change_authorized',
                'chronology_independently_verified', 'question_answered',
                'original_gate_resolved', 'coverage_modified',
                'execution_authorized', 'external_distribution_authorized')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _counter(values, states):
    return {state: values[state] for state in states}


def _claim_key(item, claim):
    return (item['item_id'], claim['claim_sha256'])


def _review_context(context, row):
    require(isinstance(context, (tuple, list)) and len(context) == 9,
            'Exact existing progress review context required')
    value, intake_pin, _, _, _, _, declaration, declaration_pin, reasons = context
    require(row['retained_review_supplied'] is True
            and intake_pin == row['clarification_intake_sha256']
            and declaration_pin == row['human_declaration_bytes_sha256'],
            'Exact retained progress declaration identity required')
    report = review.project(value, intake_pin, declaration, declaration_pin, reasons)
    require(report[review.PIN] == row['clarification_review_sha256']
            and report['packet_sha256'] == row['packet_sha256']
            and report['supplement_sha256'] == row['supplement_sha256'],
            'Reproduced human review differs from exact progress job')
    for key in ('claim_count', 'citation_count', 'claim_state_counts', 'citation_state_counts',
                'claims_with_dispositions_count', 'citations_with_dispositions_count',
                'unique_reason_count', 'reason_bytes_total'):
        require(report[key] == row[key], 'Reproduced human review denominator differs')
    claims = {}
    progress_claims = {(claim['item_id'], claim['claim_sha256']): claim for claim in row['claim_rows']}
    for item in report['items']:
        for claim in item['claims']:
            key = _claim_key(item, claim)
            require(key in progress_claims and key not in claims,
                    'Reproduced claim does not match frozen progress population')
            original = progress_claims[key]
            require(all(original[k] == claim[k] for k in ('original_claim_row_sha256',
                                                          'declared_state', 'citation_count'))
                    and original['unreviewed_citation_count'] == sum(
                        c['declared_state'] == review.CITATION_STATES[0] for c in claim['citations']),
                    'Reproduced exact claim disposition differs from progress row')
            citations = {}
            for citation in claim['citations']:
                pin = citation['citation_row_sha256']
                require(matrix.pin(pin) and pin not in citations,
                        'Distinct exact original citation identities required within each claim')
                require(citation['declared_state'] in review.CITATION_STATES,
                        'Unknown reproduced human citation disposition')
                citations[pin] = {
                    'citation_row_sha256': pin, 'kind': citation['kind'],
                    'declared_state': citation['declared_state'],
                }
            require(len(citations) == claim['citation_count'],
                    'Reproduced exact citation denominator differs')
            claims[key] = {
                'original_claim_row_sha256': claim['original_claim_row_sha256'],
                'declared_state': claim['declared_state'],
                'reason_bytes_sha256': claim['reason_bytes_sha256'],
                'citations': citations,
            }
    require(set(claims) == set(progress_claims),
            'Reproduced human review claim population differs')
    return claims, len(canonical(report))


def _roster(claims):
    return {key: (claim['original_claim_row_sha256'],
                  {pin: citation['kind'] for pin, citation in claim['citations'].items()})
            for key, claim in claims.items()}


def _reason_transition(left, right):
    if left is None or right is None:
        return REASON_TRANSITIONS[-1]
    a, b = left['reason_bytes_sha256'], right['reason_bytes_sha256']
    if a is None:
        return REASON_TRANSITIONS[0] if b is None else REASON_TRANSITIONS[2]
    if b is None:
        return REASON_TRANSITIONS[3]
    return REASON_TRANSITIONS[1] if a == b else REASON_TRANSITIONS[4]


def _citation_transition(left, right):
    if left is None:
        return CITATION_TRANSITIONS[4] if right is None else CITATION_TRANSITIONS[2]
    if right is None:
        return CITATION_TRANSITIONS[3]
    return CITATION_TRANSITIONS[0] if left['declared_state'] == right['declared_state'] else CITATION_TRANSITIONS[1]


def _state(value):
    return value['declared_state'] if value is not None else MISSING


def _reason_present(value):
    return None if value is None else value['reason_bytes_sha256'] is not None


def _claim_transition(left, right, reason, changed_citations):
    if left is None:
        return CLAIM_TRANSITIONS[4] if right is None else CLAIM_TRANSITIONS[2]
    if right is None:
        return CLAIM_TRANSITIONS[3]
    changed = (left['declared_state'] != right['declared_state']
               or reason not in REASON_TRANSITIONS[:2] or changed_citations)
    return CLAIM_TRANSITIONS[1] if changed else CLAIM_TRANSITIONS[0]


def _unknown_job(row):
    """Preserve the complete frozen denominator even without any detail binding."""
    return {
        'job_ordinal': row['job_ordinal'], 'supplement_sha256': row['supplement_sha256'],
        'claim_count': row['claim_count'], 'citation_count': row['citation_count'],
        'before_binding_supplied': False, 'after_binding_supplied': False,
        'known_citation_identity_count': 0,
        'unidentified_citation_count': row['citation_count'],
        'claim_transition_counts': _counter(Counter({CLAIM_TRANSITIONS[4]: row['claim_count']}), CLAIM_TRANSITIONS),
        'citation_transition_counts': _counter(Counter({CITATION_TRANSITIONS[4]: row['citation_count']}), CITATION_TRANSITIONS),
        'reason_transition_counts': _counter(Counter({REASON_TRANSITIONS[-1]: row['claim_count']}), REASON_TRANSITIONS),
        'exact_citation_state_changed_count': 0, 'exact_reason_changed_count': 0,
        'changed_claim_rows': [],
    }


def _job_transition(row, before, after, roster):
    if roster is None:
        require(before is None and after is None, 'Unknown roster cannot carry retained review')
        return _unknown_job(row)
    require(sum(len(citations) for _, citations in roster.values()) == row['citation_count']
            and len(roster) == row['claim_count'],
            'Exact known original citation population differs')
    claims, citations, reasons = Counter(), Counter(), Counter()
    changed = []
    for key, (original_pin, original_citations) in sorted(roster.items()):
        left = before[key] if before is not None else None
        right = after[key] if after is not None else None
        reason = _reason_transition(left, right)
        reasons[reason] += 1
        local = Counter()
        changes = []
        for pin, kind in sorted(original_citations.items()):
            a = left['citations'][pin] if left is not None else None
            b = right['citations'][pin] if right is not None else None
            state = _citation_transition(a, b)
            local[state] += 1
            if state not in (CITATION_TRANSITIONS[0], CITATION_TRANSITIONS[4]):
                changes.append({'citation_row_sha256': pin, 'kind': kind,
                                'transition': state, 'before_state': _state(a),
                                'after_state': _state(b)})
        citations.update(local)
        claim_kind = _claim_transition(left, right, reason, bool(changes))
        claims[claim_kind] += 1
        if claim_kind not in (CLAIM_TRANSITIONS[0], CLAIM_TRANSITIONS[4]):
            changed.append({
                'item_id': key[0], 'claim_sha256': key[1],
                'original_claim_row_sha256': original_pin,
                'transition': claim_kind, 'before_state': _state(left), 'after_state': _state(right),
                'reason_transition': reason, 'before_reason_present': _reason_present(left),
                'after_reason_present': _reason_present(right), 'citation_count': len(original_citations),
                'citation_transition_counts': _counter(local, CITATION_TRANSITIONS),
                'changed_citations': changes,
            })
    require(sum(claims.values()) == row['claim_count'] == sum(reasons.values())
            and sum(citations.values()) == row['citation_count'],
            'Exact source-bound transition denominator differs')
    return {
        'job_ordinal': row['job_ordinal'], 'supplement_sha256': row['supplement_sha256'],
        'claim_count': row['claim_count'], 'citation_count': row['citation_count'],
        'before_binding_supplied': before is not None, 'after_binding_supplied': after is not None,
        'known_citation_identity_count': row['citation_count'], 'unidentified_citation_count': 0,
        'claim_transition_counts': _counter(claims, CLAIM_TRANSITIONS),
        'citation_transition_counts': _counter(citations, CITATION_TRANSITIONS),
        'reason_transition_counts': _counter(reasons, REASON_TRANSITIONS),
        'exact_citation_state_changed_count': citations[CITATION_TRANSITIONS[1]],
        'exact_reason_changed_count': sum(reasons[state] for state in REASON_TRANSITIONS[2:5]),
        'changed_claim_rows': changed,
    }


def _transition(before, after, details_before, details_after, roster, summary):
    rows = []
    claim_counts, citation_counts, reason_counts = Counter(), Counter(), Counter()
    for row in before['jobs']:
        ordinal = row['job_ordinal']
        item = _job_transition(row, details_before.get(ordinal), details_after.get(ordinal), roster.get(ordinal))
        rows.append(item)
        claim_counts.update(item['claim_transition_counts'])
        citation_counts.update(item['citation_transition_counts'])
        reason_counts.update(item['reason_transition_counts'])
    require(sum(claim_counts.values()) == before['claim_count'] == sum(reason_counts.values())
            and sum(citation_counts.values()) == before['citation_count'],
            'Complete source-bound transition must preserve the prepared denominator')
    changed_citations = citation_counts[CITATION_TRANSITIONS[1]]
    # Count hidden changes only within the same job with unchanged total
    # citation state distribution; never infer a paired citation swap.
    hidden = sum(row['exact_citation_state_changed_count'] for row, aggregate in zip(rows, summary['jobs'])
                 if not any(aggregate['citation_state_count_deltas'].values())
                 and row['before_binding_supplied'] and row['after_binding_supplied'])
    return {
        'transition_ordinal': summary['transition_ordinal'],
        'before_progress_sha256': before[progress.PIN], 'after_progress_sha256': after[progress.PIN],
        'identical_retained_progress_artifact': summary['identical_retained_artifact'],
        'claim_count': before['claim_count'], 'citation_count': before['citation_count'],
        'claim_transition_counts': _counter(claim_counts, CLAIM_TRANSITIONS),
        'citation_transition_counts': _counter(citation_counts, CITATION_TRANSITIONS),
        'reason_transition_counts': _counter(reason_counts, REASON_TRANSITIONS),
        'exact_citation_state_changed_count': changed_citations,
        'citation_state_changes_in_jobs_with_unchanged_aggregate_counts': hidden,
        'exact_reason_changed_count': sum(row['exact_reason_changed_count'] for row in rows),
        'unidentified_citation_count': sum(row['unidentified_citation_count'] for row in rows),
        'jobs': rows,
    }


def project(snapshots):
    """Reproduce supplied declaration contexts and compare exact citation histories.

    Each entry is (progress report, independent progress digest, mapping from
    exact job ordinal to the existing nine-field review context). A file-based
    operator must independently reproduce those contexts from source files;
    this function cannot establish that the in-memory inputs came from disk.
    """
    require(isinstance(snapshots, (list, tuple)) and 2 <= len(snapshots) <= history.MAX_SNAPSHOTS,
            'Explicit bounded retained source history observation population required')
    for item in snapshots:
        require(isinstance(item, (list, tuple)) and len(item) == 3,
                'Exact retained progress and review contexts required')
    aggregate = history.project([(value, expected) for value, expected, _ in snapshots])
    material, roster = [], {}
    total = 0
    observed_jobs = Counter()
    # Check same review digest for consistent recomputation independently
    # across observations. Do not retain the reason bytes in the result.
    identities = {}
    for value, _, contexts in snapshots:
        require(isinstance(contexts, dict) and all(type(key) is int for key in contexts),
                'Explicit exact retained review context mapping required')
        supplied = {row['job_ordinal'] for row in value['jobs'] if row['retained_review_supplied']}
        require(set(contexts) == supplied, 'Missing or foreign supplied review context')
        details = {}
        for row in value['jobs']:
            ordinal = row['job_ordinal']
            if ordinal not in supplied:
                continue
            claims, count = _review_context(contexts[ordinal], row)
            total += count
            require(total <= MAX_REVIEW_BYTES, 'Combined reproduced human review byte budget exceeded')
            original = _roster(claims)
            require(ordinal not in roster or original == roster[ordinal],
                    'Exact original citation roster changed between observations')
            roster[ordinal] = original
            key = (ordinal, row['clarification_review_sha256'])
            # Claims mapping uses tuple keys, so compare the structured
            # value directly; no non-JSON object is serialized.
            require(key not in identities or claims == identities[key],
                    'Repeated retained review identity reproduced different details')
            identities[key] = claims
            details[ordinal] = claims
            observed_jobs[ordinal] += 1
        material.append(details)
    transitions = [
        _transition(snapshots[i][0], snapshots[i + 1][0], material[i], material[i + 1], roster, summary)
        for i, summary in enumerate(aggregate['transitions'])
    ]
    first = snapshots[0][0]
    jobs = [{
        'job_ordinal': row['job_ordinal'], 'supplement_sha256': row['supplement_sha256'],
        'claim_count': row['claim_count'], 'citation_count': row['citation_count'],
        'observations_with_binding': observed_jobs[row['job_ordinal']],
        'observations_without_binding': len(snapshots) - observed_jobs[row['job_ordinal']],
        'citation_roster_observed': row['job_ordinal'] in roster,
        'known_citation_identity_count': row['citation_count'] if row['job_ordinal'] in roster else 0,
    } for row in first['jobs']]
    known = sum(row['known_citation_identity_count'] for row in jobs)
    result = {
        'format': FORMAT, 'aggregate_progress_history_sha256': aggregate[history.PIN],
        'prepared_review_package_sha256': first['prepared_review_package_sha256'],
        'frozen_population_sha256': aggregate['frozen_population_sha256'],
        'snapshot_count': len(snapshots), 'transition_count': len(transitions),
        'prepared_job_count': first['prepared_job_count'], 'claim_count': first['claim_count'],
        'citation_count': first['citation_count'], 'known_citation_identity_count': known,
        'unidentified_citation_count': first['citation_count'] - known,
        'snapshot_progress_sha256': [expected for _, expected, _ in snapshots],
        'reproduced_review_observation_count': sum(observed_jobs.values()),
        'jobs': jobs, 'transitions': transitions,
        'comparison_basis': 'recomputed_supplied_review_declarations_and_reasons',
        'source_file_reproduction_claimed': False,
        'reason_digest_comparison_only': True, 'reason_digests_included': False,
        'proposal_text_included': False, 'reason_text_included': False, 'source_paths_included': False,
        'missing_binding_does_not_establish_revocation': True,
        'observation_order_is_declared_not_verified_chronology': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private exact citation history exceeds byte budget')
    return result


def page(result, expected, *, transition_ordinal, job_ordinal=None, mode='citations',
         include_binding_changes=False, offset=0, limit=20):
    """Page a recomputed result; the caller must reproduce it before use."""
    require(matrix.pin(expected) and result.get(PIN) == expected
            and result.get('format') == FORMAT
            and digest({key: value for key, value in result.items() if key != PIN}) == expected,
            'Independent exact recomputed source history required')
    ordinal = matrix.integer(transition_ordinal, 1, result['transition_count'])
    require(mode in ('claims', 'citations', 'reasons') and type(include_binding_changes) is bool,
            'Explicit supported source history query required')
    transition = result['transitions'][ordinal - 1]
    jobs = transition['jobs']
    if job_ordinal is not None:
        matrix.integer(job_ordinal, 1, 10)
        require(any(row['job_ordinal'] == job_ordinal for row in jobs),
                'Selected job is not in this frozen prepared population')
        jobs = [row for row in jobs if row['job_ordinal'] == job_ordinal]
    rows = []
    for job in jobs:
        for claim in job['changed_claim_rows']:
            key = {'job_ordinal': job['job_ordinal'], 'item_id': claim['item_id'],
                   'claim_sha256': claim['claim_sha256']}
            if mode == 'citations':
                rows.extend({**key, **citation} for citation in claim['changed_citations']
                            if include_binding_changes or citation['transition'] == CITATION_TRANSITIONS[1])
            elif mode == 'claims':
                if include_binding_changes or claim['transition'] == CLAIM_TRANSITIONS[1]:
                    rows.append({**key, **{k: v for k, v in claim.items()
                                         if k not in ('item_id', 'claim_sha256', 'changed_citations')}})
            elif (claim['reason_transition'] in REASON_TRANSITIONS[2:5]
                  or (include_binding_changes and claim['reason_transition'] == REASON_TRANSITIONS[-1])):
                rows.append({**key, 'reason_transition': claim['reason_transition'],
                             'before_reason_present': claim['before_reason_present'],
                             'after_reason_present': claim['after_reason_present']})
    start = matrix.integer(offset, 0, len(rows))
    count = matrix.integer(limit, 1, 100)
    end = min(start + count, len(rows))
    page_result = {
        'format': PAGE_FORMAT, 'source_history_sha256': expected, 'transition_ordinal': ordinal,
        'job_ordinal': job_ordinal, 'mode': mode, 'include_binding_changes': include_binding_changes,
        'matching_job_count': len(jobs), 'frozen_claim_count': sum(row['claim_count'] for row in jobs),
        'frozen_citation_count': sum(row['citation_count'] for row in jobs),
        'unidentified_citation_count': sum(row['unidentified_citation_count'] for row in jobs),
        'matching_changed_row_count': len(rows), 'offset': start, 'limit': count,
        'returned_count': end - start, 'next_offset': end if end < len(rows) else None,
        'rows': deepcopy(rows[start:end]), **dict.fromkeys(FALSE_FIELDS, False),
    }
    page_result[PAGE_PIN] = digest(page_result)
    require(len(canonical(page_result)) <= MAX_PAGE_BYTES, 'Private source history page exceeds byte budget')
    return page_result
