"""Explicit reauthoring of stale human question traces.

The original batch package is retained, independently reproduced, and never
edited. A newly supplied review can change the exact reviewed claim digest,
make a previous association structurally ineligible, or expose additional
same-item candidates. None of these changes determines semantic relevance.

For every selected stale job, a human must explicitly resolve every prior
association and explicitly choose any additions. Even a byte-identical
candidate is not automatically carried forward.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch as batch
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-status.v1'
PIN = 'advisory_customer_pilot_clarification_trace_reauthor_status_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-selection.v1'
RESULT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-result.v1'
RESULT_PIN = 'advisory_customer_pilot_clarification_trace_reauthor_result_sha256'
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 4 * 1024 * 1024
MAX_CANDIDATES = 8192
JOB_STATES = ('exact_original_review', 'last_review_not_supplied', 'different_last_review')
PRIOR_STATES = ('candidate_unchanged', 'candidate_review_row_changed', 'candidate_no_longer_eligible',
                'candidate_availability_unknown_missing_review')
DECISIONS = ('drop', 'retain_declared_state', 'replace_declared_state')
FALSE_FIELDS = ('automatic_association_performed', 'semantic_relevance_inferred',
                'source_truth_verified', 'reviewer_identity_authenticated',
                'latest_review_chronology_verified', 'unobserved_reviews_ruled_out',
                'prior_trace_modified', 'coverage_modified', 'question_answered',
                'original_gate_resolved', 'execution_authorized', 'external_distribution_authorized')
LINK_FIELDS = ('question_sha256', 'question_link_row_sha256', 'claim_sha256',
               'reviewed_claim_row_sha256', 'declared_association_state')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _sealed(value, field, expected, format_name):
    require(isinstance(value, dict) and value.get('format') == format_name
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: row for key, row in value.items() if key != field}) == expected,
            'Independent exact retained reauthor input required')


def _pair(row):
    return row['question_sha256'], row['claim_sha256']


def _pins(row, keys):
    require(all(matrix.pin(row[key]) for key in keys), 'Exact private trace identities required')


def _job_roster(value):
    return {row['job_ordinal']: row for row in value['jobs']}


def _candidate_rows(population):
    """Project only fixed candidate identities and declared states.

    The existing batch/trace candidate generation is authoritative. The
    projection keeps its original order, independent digest, and explicit
    pair membership; overlap alone is never treated as an association.
    """
    rows, seen = [], set()
    for question in population['questions']:
        _pins(question, ('question_sha256', 'question_link_row_sha256', 'item_id'))
        for claim in question['possible_exact_same_item_reviewed_claims']:
            row = {
                'question_sha256': question['question_sha256'],
                'question_link_row_sha256': question['question_link_row_sha256'],
                'item_id': question['item_id'],
                'claim_sha256': claim['claim_sha256'],
                'reviewed_claim_row_sha256': claim['reviewed_claim_row_sha256'],
                'claim_declared_state': claim['claim_declared_state'],
            }
            _pins(row, ('claim_sha256', 'reviewed_claim_row_sha256'))
            pair = _pair(row)
            require(pair not in seen, 'Repeated current question and claim candidate')
            seen.add(pair)
            rows.append(row)
            require(len(rows) <= MAX_CANDIDATES, 'Private reauthor candidate population exceeds budget')
    return rows


def _old_jobs(original, original_pin, old_spec, old_spec_pin, old_batch, old_batch_pin):
    """Bind the reproduced original batch and explicit original selection."""
    history.validate_snapshot(original, original_pin)
    _sealed(old_batch, batch.PIN, old_batch_pin, batch.FORMAT)
    matrix.exact(old_spec, ('format', 'review_progress_sha256', 'jobs'))
    require(matrix.pin(old_spec_pin) and digest(old_spec) == old_spec_pin
            and old_spec['format'] == batch.SPEC
            and old_spec['review_progress_sha256'] == original_pin
            and old_batch['review_progress_sha256'] == original_pin
            and old_batch['specification_bytes_sha256'] == old_spec_pin
            and old_batch['prepared_review_package_sha256'] == original['prepared_review_package_sha256']
            and old_batch['original_job_count'] == original['original_job_count']
            and old_batch['automatic_association_performed'] is False
            and old_batch['coverage_modified'] is False
            and old_batch['execution_authorized'] is False
            and old_batch['external_distribution_authorized'] is False,
            'Original retained trace package does not match first review observation')
    jobs, reports = old_spec['jobs'], old_batch['jobs']
    require(isinstance(jobs, list) and isinstance(reports, list)
            and 1 <= len(jobs) == len(reports) == old_batch['selected_trace_job_count'] <= 10,
            'Exact original traced job population required')
    original_rows = _job_roster(original)
    result = []
    order = []
    for selected, retained in zip(jobs, reports):
        matrix.exact(selected, ('job_ordinal', 'progress_row_sha256', 'candidate_population_sha256',
                                'clarification_review_sha256', 'trace_specification',
                                'trace_specification_bytes_sha256'))
        ordinal = matrix.integer(selected['job_ordinal'], 1, original['original_job_count'])
        require(ordinal in original_rows and ordinal == retained['job_ordinal'],
                'Original trace selection and report job identity differs')
        row = original_rows[ordinal]
        spec = selected['trace_specification']
        matrix.exact(spec, ('format', 'clarification_intake_sha256', 'question_drilldown_sha256',
                            'selection_sha256', 'clarification_review_sha256', 'associations'))
        require(row['retained_review_supplied'] is True
                and row['clarification_review_sha256'] == selected['clarification_review_sha256']
                and row['clarification_review_sha256'] == retained['clarification_review_sha256']
                and digest(row) == selected['progress_row_sha256']
                and spec['format'] == trace.SPEC
                and spec['clarification_intake_sha256'] == row['clarification_intake_sha256']
                and spec['clarification_intake_sha256'] == retained['clarification_intake_sha256']
                and spec['clarification_review_sha256'] == row['clarification_review_sha256']
                and digest(spec) == selected['trace_specification_bytes_sha256']
                and selected['trace_specification_bytes_sha256'] == retained['trace_specification_bytes_sha256'],
                'Original trace source or exact retained review differs')
        _pins(spec, ('question_drilldown_sha256', 'selection_sha256'))
        _pins(retained, ('trace_sha256',))
        _pins(selected, ('candidate_population_sha256',))
        links = spec['associations']
        require(isinstance(links, list) and len(links) <= trace.MAX_LINKS
                and retained['explicit_association_count'] == len(links),
                'Exact original explicit association roster required')
        seen = set()
        counts = Counter()
        for link in links:
            matrix.exact(link, LINK_FIELDS)
            _pins(link, LINK_FIELDS[:4])
            require(_pair(link) not in seen and link['declared_association_state'] in trace.LINK_STATES,
                    'Unknown or repeated original explicit association')
            seen.add(_pair(link))
            counts[link['declared_association_state']] += 1
        require(retained['association_state_counts'] == {state: counts[state] for state in trace.LINK_STATES},
                'Original explicit association denominator differs')
        order.append(ordinal)
        result.append((row, spec, retained))
    require(order == sorted(set(order)) and sum(len(spec['associations']) for _, spec, _ in result)
            == old_batch['explicit_association_count'],
            'Exact original traced manifest order or association denominator differs')
    return result


def _prior_rows(links, candidates, missing):
    by_pair = {_pair(row): row for row in candidates}
    counts = Counter()
    rows = []
    for link in links:
        candidate = by_pair.get(_pair(link))
        if missing:
            state = PRIOR_STATES[3]
        elif candidate is None:
            state = PRIOR_STATES[2]
        else:
            require(link['question_link_row_sha256'] == candidate['question_link_row_sha256'],
                    'Original exact question link identity changed')
            state = PRIOR_STATES[0] if link['reviewed_claim_row_sha256'] == candidate['reviewed_claim_row_sha256'] else PRIOR_STATES[1]
        counts[state] += 1
        rows.append({
            'question_sha256': link['question_sha256'], 'claim_sha256': link['claim_sha256'],
            'original_association_row_sha256': digest(link),
            'original_declared_association_state': link['declared_association_state'],
            'original_reviewed_claim_row_sha256': link['reviewed_claim_row_sha256'],
            'current_candidate_row_sha256': digest(candidate) if candidate is not None else None,
            'current_reviewed_claim_row_sha256': candidate['reviewed_claim_row_sha256'] if candidate is not None else None,
            'state': state,
            'explicit_reaffirmation_required': candidate is not None,
        })
    return rows, counts


def _status(original, original_pin, old_spec, old_spec_pin, old_batch, old_batch_pin,
            latest, latest_pin, contexts):
    aggregate = history.project([(original, original_pin), (latest, latest_pin)])
    retained_jobs = _old_jobs(original, original_pin, old_spec, old_spec_pin, old_batch, old_batch_pin)
    current = batch.candidates(latest, latest_pin, contexts)
    latest_rows = _job_roster(latest)
    options = _job_roster(current)
    rows, counts, prior_counts = [], Counter(), Counter()
    candidate_total = 0
    for original_row, spec, retained in retained_jobs:
        ordinal = original_row['job_ordinal']
        row = latest_rows[ordinal]
        option = options.get(ordinal)
        missing = not row['retained_review_supplied']
        state = (JOB_STATES[1] if missing else JOB_STATES[0]
                 if row['clarification_review_sha256'] == original_row['clarification_review_sha256']
                 else JOB_STATES[2])
        counts[state] += 1
        require((option is None) is missing,
                'Exact last supplied review candidate availability differs')
        candidates = []
        if option is not None:
            population = option['candidate_population']
            require(option['progress_row_sha256'] == digest(row)
                    and option['candidate_population_sha256'] == digest(population)
                    and population['clarification_intake_sha256'] == spec['clarification_intake_sha256']
                    and population['question_drilldown_sha256'] == spec['question_drilldown_sha256']
                    and population['selection_sha256'] == spec['selection_sha256'],
                    'Last supplied candidate population differs from frozen trace sources')
            candidates = _candidate_rows(population)
        candidate_total += len(candidates)
        require(candidate_total <= MAX_CANDIDATES, 'Combined private reauthor candidate budget exceeded')
        prior, by_state = _prior_rows(spec['associations'], candidates, missing)
        if state == JOB_STATES[0]:
            require(not any(by_state[key] for key in PRIOR_STATES[1:]),
                    'Same exact review cannot change original association candidate rows')
        prior_counts.update(by_state)
        original_pairs = {_pair(link) for link in spec['associations']}
        rows.append({
            'job_ordinal': ordinal, 'supplement_sha256': row['supplement_sha256'],
            'original_trace_sha256': retained['trace_sha256'],
            'original_trace_specification_bytes_sha256': retained['trace_specification_bytes_sha256'],
            'original_review_sha256': original_row['clarification_review_sha256'],
            'last_supplied_review_sha256': row['clarification_review_sha256'],
            'last_progress_row_sha256': digest(row),
            'current_candidate_population_sha256': option['candidate_population_sha256'] if option else None,
            'state': state, 'reauthor_candidate': state == JOB_STATES[2],
            'original_association_count': len(prior),
            'original_association_state_counts': {key: by_state[key] for key in PRIOR_STATES},
            'current_candidate_count': len(candidates),
            'current_candidates_not_previously_associated_count':
                sum(_pair(candidate) not in original_pairs for candidate in candidates),
            'prior_associations': prior, 'current_candidates': candidates,
        })
    result = {
        'format': FORMAT, 'original_progress_sha256': original_pin,
        'last_supplied_progress_sha256': latest_pin,
        'original_trace_batch_sha256': old_batch_pin,
        'original_trace_batch_specification_sha256': old_spec_pin,
        'frozen_population_sha256': aggregate['frozen_population_sha256'],
        'prepared_review_package_sha256': original['prepared_review_package_sha256'],
        'original_traced_job_count': len(rows), 'reauthor_candidate_count': counts[JOB_STATES[2]],
        'job_state_counts': {key: counts[key] for key in JOB_STATES},
        'original_association_count': sum(prior_counts.values()),
        'original_association_state_counts': {key: prior_counts[key] for key in PRIOR_STATES},
        'current_candidate_count': candidate_total, 'jobs': rows,
        'last_observation_is_explicit_not_independently_latest': True,
        'all_prior_associations_require_explicit_resolution_for_selected_jobs': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private trace reauthor status exceeds byte budget')
    return result


def project(original, original_pin, old_spec, old_spec_pin, old_batch, old_batch_pin,
            latest, latest_pin, contexts):
    return _status(original, original_pin, old_spec, old_spec_pin, old_batch, old_batch_pin,
                   latest, latest_pin, contexts)


def _candidate_link(candidate, state):
    require(state in trace.LINK_STATES, 'Explicit supported human association state required')
    return {**{key: candidate[key] for key in LINK_FIELDS[:4]},
            'declared_association_state': state}


def _selected_job(row, decisions, additions):
    require(row['reauthor_candidate'] is True and row['state'] == JOB_STATES[2],
            'Only exact changed retained review jobs can be reauthored')
    candidates = {_pair(candidate): candidate for candidate in row['current_candidates']}
    prior = row['prior_associations']
    require(isinstance(decisions, list) and len(decisions) == len(prior),
            'Every original association needs an explicit resolution, including explicit drops')
    require(isinstance(additions, list) and len(additions) <= trace.MAX_LINKS,
            'Explicit new association roster required, including an empty roster')
    links, resolved, added = {}, [], []
    counts = Counter()
    for original, decision in zip(prior, decisions):
        matrix.exact(decision, ('prior_association_row_sha256', 'decision', 'candidate_row_sha256',
                                'declared_association_state'))
        kind = decision['decision']
        require(kind in DECISIONS and decision['prior_association_row_sha256'] == digest(original),
                'Exact ordered prior association resolution required')
        pair = _pair(original)
        candidate = candidates.get(pair)
        state = decision['declared_association_state']
        if kind == DECISIONS[0]:
            require(decision['candidate_row_sha256'] is None and state is None,
                    'Explicit dropped association cannot carry a replacement')
        else:
            require(candidate is not None and decision['candidate_row_sha256'] == digest(candidate),
                    'Explicit reaffirmation requires an exact currently eligible candidate')
            require(state in trace.LINK_STATES
                    and (state == original['original_declared_association_state']) is (kind == DECISIONS[1]),
                    'Explicit retention versus replacement of declared association state differs')
            links[pair] = _candidate_link(candidate, state)
        counts[kind] += 1
        resolved.append(deepcopy(decision))
    original_pairs = {_pair(row) for row in prior}
    for addition in additions:
        matrix.exact(addition, ('question_sha256', 'claim_sha256', 'candidate_row_sha256',
                                'declared_association_state'))
        pair = _pair(addition)
        require(pair not in original_pairs and pair not in links and pair in candidates
                and addition['candidate_row_sha256'] == digest(candidates[pair]),
                'New association must be a distinct exact current candidate not previously associated')
        links[pair] = _candidate_link(candidates[pair], addition['declared_association_state'])
        added.append(deepcopy(addition))
    require(len(links) <= trace.MAX_LINKS, 'Replacement explicit association population exceeds budget')
    order = {_pair(candidate): i for i, candidate in enumerate(row['current_candidates'])}
    require([_pair(item) for item in added] == sorted((_pair(item) for item in added), key=order.get),
            'New explicit associations must retain original candidate order')
    replacement = [links[pair] for pair in sorted(links, key=order.get)]
    result = {
        'job_ordinal': row['job_ordinal'], 'status_row_sha256': digest(row),
        'prior_decisions': resolved, 'new_associations': added,
        'prior_decision_counts': {key: counts[key] for key in DECISIONS},
        'replacement_association_count': len(replacement),
    }
    return result, replacement


def specification(status, expected, choices):
    _sealed(status, PIN, expected, FORMAT)
    require(isinstance(choices, (list, tuple)) and 1 <= len(choices) <= status['reauthor_candidate_count'],
            'Explicit bounded selected stale trace jobs required')
    jobs = _job_roster(status)
    rows, batch_choices = [], []
    order = []
    for choice in choices:
        require(isinstance(choice, (list, tuple)) and len(choice) == 4,
                'Explicit job, status row, prior decisions and additions required')
        ordinal, pin, decisions, additions = choice
        matrix.integer(ordinal, 1, 10)
        require(ordinal in jobs and matrix.pin(pin) and digest(jobs[ordinal]) == pin,
                'Selected stale trace job or current candidate population changed')
        row = jobs[ordinal]
        selected, links = _selected_job(row, decisions, additions)
        rows.append(selected)
        batch_choices.append((ordinal, row['last_progress_row_sha256'],
                              row['current_candidate_population_sha256'], links))
        order.append(ordinal)
    require(order == sorted(set(order)), 'Distinct selected stale jobs must retain manifest order')
    result = {'format': SPEC, 'reauthor_status_sha256': expected, 'selected_jobs': rows}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private reauthor selection exceeds byte limit')
    return result, batch_choices


def validate_specification(status, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'reauthor_status_sha256', 'selected_jobs'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact reauthor selection required')
    require(isinstance(spec['selected_jobs'], list), 'Explicit reauthor job roster required')
    choices = []
    for row in spec['selected_jobs']:
        matrix.exact(row, ('job_ordinal', 'status_row_sha256', 'prior_decisions', 'new_associations',
                           'prior_decision_counts', 'replacement_association_count'))
        choices.append((row['job_ordinal'], row['status_row_sha256'],
                        row['prior_decisions'], row['new_associations']))
    rebuilt, batch_choices = specification(status, expected, choices)
    require(rebuilt == spec, 'Exact retained explicit reauthor selection differs')
    return batch_choices


def reauthor(status, expected, latest, latest_pin, contexts, spec, spec_pin):
    """Produce ordinary compatible trace batch products through existing validators."""
    choices = validate_specification(status, expected, spec, spec_pin)
    require(latest_pin == status['last_supplied_progress_sha256']
            and latest[progress.PIN] == latest_pin,
            'Exact last supplied progress must be reproduced for replacement trace')
    new_spec = batch.specification(latest, latest_pin, contexts, choices)
    new_pin = digest(new_spec)
    value, products = batch.project(latest, latest_pin, contexts, new_spec, new_pin)
    original = _job_roster(status)
    rows, counts = [], Counter()
    for selection, row in zip(spec['selected_jobs'], value['jobs']):
        ordinal = selection['job_ordinal']
        source = original[ordinal]
        require(row['job_ordinal'] == ordinal
                and row['clarification_review_sha256'] == source['last_supplied_review_sha256']
                and row['explicit_association_count'] == selection['replacement_association_count'],
                'Exact replacement trace differs from explicit reauthor selection')
        counts.update(selection['prior_decision_counts'])
        rows.append({
            'job_ordinal': ordinal, 'original_trace_sha256': source['original_trace_sha256'],
            'replacement_trace_sha256': row['trace_sha256'],
            'original_review_sha256': source['original_review_sha256'],
            'replacement_review_sha256': row['clarification_review_sha256'],
            'original_association_count': source['original_association_count'],
            'prior_decision_counts': deepcopy(selection['prior_decision_counts']),
            'new_association_count': len(selection['new_associations']),
            'replacement_association_count': row['explicit_association_count'],
        })
    result = {
        'format': RESULT, 'reauthor_status_sha256': expected, 'reauthor_selection_sha256': spec_pin,
        'replacement_trace_batch_specification_sha256': new_pin,
        'replacement_trace_batch_sha256': value[batch.PIN],
        'selected_job_count': len(rows), 'original_traced_job_count': status['original_traced_job_count'],
        'original_traced_jobs_not_selected_count': status['original_traced_job_count'] - len(rows),
        'prior_decision_counts': {key: counts[key] for key in DECISIONS},
        'replacement_association_count': value['explicit_association_count'],
        'new_association_count': sum(row['new_association_count'] for row in rows),
        'jobs': rows, **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[RESULT_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private replacement trace result exceeds byte budget')
    return result, new_spec, value, products
