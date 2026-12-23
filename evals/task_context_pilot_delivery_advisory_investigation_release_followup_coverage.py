"""Reconcile every selected release fact through returned advice and follow-up work.

The original request roster is the denominator, including facts never
referenced by any returned proposal. A proposal may refer to several facts
and several tasks may investigate one proposal. Counts of those edges are
not counts of independent cases, resolved actions, or verified outcomes.
Callers must independently reproduce all retained sources.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_release_handoff as handoff
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_plan_source as adapter
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_status as status
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

FORMAT = 'openworkgraph.delivery-advisory-release-followup-coverage.v1'
PIN = 'advisory_release_followup_coverage_sha256'
MAX_REPORT_BYTES = 2 * 1024 * 1024
FACT_STATES = ('unreferenced_by_returned_advice', 'no_investigate_declaration',
               'investigation_unplanned', 'followup_evidence_unobserved',
               'followup_criteria_incomplete', 'followup_acceptance_unobserved',
               'followup_acceptance_incomplete', 'all_linked_local_acceptance_declared')
PROPOSAL_STATES = ('pending_human_declaration', 'more_context_declared', 'declined',
                   *FACT_STATES[2:])
require = planning.require
digest = planning.digest
canonical = planning.canonical


def _custody(request_raw, custody, custody_pin, returned, return_pin):
    original = decision._source(returned, return_pin)
    request = handoff._request(request_raw)
    require(isinstance(custody, dict) and facts.pin(custody_pin)
            and custody.get(handoff.PIN) == custody_pin
            and digest({key: value for key, value in custody.items() if key != handoff.PIN}) == custody_pin
            and custody['format'] == handoff.CUSTODY
            and custody['request_bytes_sha256'] == handoff._bytes_pin(request_raw)
            and custody['request_byte_count'] == len(request_raw)
            and custody['packet_bytes_sha256'] == request['packet_bytes_sha256']
            and returned['custody_sha256'] == custody_pin
            and returned['packet_bytes_sha256'] == request['packet_bytes_sha256']
            and returned['release_history_sha256'] == custody['release_history_sha256']
            and returned['release_context_chain_sha256'] == custody['release_context_chain_sha256']
            and all(custody.get(key) is False for key in
                    (*handoff.cohort.FALSE_FIELDS, 'case_independence_verified',
                     'provider_delivery_verified', 'prior_context_consumption_verified'))
            and type(custody.get('resolved_original_action_count')) is int
            and custody['resolved_original_action_count'] == 0,
            'Original retained release request and returned advice custody differs')
    rows = request['packet']['facts']
    refs = custody['references']
    require(isinstance(refs, list) and len(rows) == len(refs) == custody['selected_fact_count'],
            'Original selected fact population differs')
    lookup = {}
    for row, ref in zip(rows, refs):
        name = row['reference']
        require(name == ref['reference'] and name not in lookup
                and row['fact']['kind'] in facts.KINDS
                and row['fact']['kind'] == ref['kind']
                and ref['fact_sha256'] == digest(row['fact']),
                'Original minimized fact correspondence differs')
        handoff._selector({key: ref[key] for key in handoff.SELECTOR_KEYS})
        require(all(facts.pin(ref[key]) for key in ('query_sha256', 'page_sha256')),
                'Original selected fact lacks exact page provenance')
        lookup[name] = ref
    for proposal in original:
        require(all(ref == lookup.get(ref['reference']) for ref in proposal['original_references']),
                'Returned advice references differ from original selected fact custody')
    return rows, lookup


def _plan(decisions, decision_pin, returned, return_pin, plan, plan_pin):
    rows = adapter.source(decisions, decision_pin)
    require(decisions['return_report_sha256'] == return_pin
            and [row['original_untrusted_proposal'] for row in rows] == returned['proposals'],
            'Original release decision does not bind returned proposal population')
    require(isinstance(plan, dict) and facts.pin(plan_pin) and plan.get(planning.PIN) == plan_pin,
            'Independent retained follow-up plan digest required')
    spec = planning.specification(decisions, decision_pin)
    spec['tasks'] = [{key: deepcopy(row[key]) for key in planning.TASK_KEYS} for row in plan['tasks']]
    original = planning.project(decisions, decision_pin, spec, digest(spec))
    require(original == plan and original[planning.PIN] == plan_pin,
            'Retained follow-up plan differs from exact original plan and decision')
    return rows


def _task_population(plan, plan_pin, evidence, evidence_pin, review, review_pin):
    population = status._population(plan, plan_pin, evidence, evidence_pin, review, review_pin)
    rows = population['task']
    by_id = {}
    for row in rows:
        key = row['task_id']
        require(key not in by_id, 'Duplicate follow-up task identity')
        by_id[key] = row
    return rows, by_id


def _progress(tasks):
    if not tasks:
        return FACT_STATES[2]
    if any(row['evidence_disposition'] is None for row in tasks):
        return FACT_STATES[3]
    if any(row['evidence_disposition'] != intake.TASK_DISPOSITIONS[-1] for row in tasks):
        return FACT_STATES[4]
    if any(row['acceptance_disposition'] is None for row in tasks):
        return FACT_STATES[5]
    if any(row['acceptance_disposition'] != acceptance.DISPOSITIONS[-1] for row in tasks):
        return FACT_STATES[6]
    return FACT_STATES[7]


def _proposal(row, planned, tasks):
    ids = planned['task_ids']
    linked = [tasks[name] for name in ids]
    state = row['declared_human_disposition']
    require(all(row['proposal_number'] in task['proposal_numbers'] for task in linked),
            'Follow-up task does not link the exact original proposal')
    if state == 'investigate':
        progress = _progress(linked)
    else:
        require(not linked, 'Ineligible release proposal cannot carry follow-up tasks')
        progress = {'pending': PROPOSAL_STATES[0], 'need_more_context': PROPOSAL_STATES[1],
                    'decline': PROPOSAL_STATES[2]}[state]
    return {
        'proposal_number': row['proposal_number'], 'proposal_sha256': row['proposal_sha256'],
        'human_declaration_sha256': digest(row), 'references': list(row['references']),
        'declared_human_disposition': state, 'planning_state': planned['planning_state'],
        'task_ids': list(ids), 'linked_task_count': len(linked), 'followup_state': progress,
        'linked_tasks_with_declared_criteria_met': sum(
            task['evidence_disposition'] == intake.TASK_DISPOSITIONS[-1] for task in linked),
        'linked_tasks_with_local_acceptance_declared': sum(
            task['acceptance_disposition'] == acceptance.DISPOSITIONS[-1] for task in linked),
        'original_action_resolved': False, 'execution_authorized': False,
    }


def _fact(row, ref, linked, tasks):
    eligible = [proposal for proposal in linked if proposal['declared_human_disposition'] == 'investigate']
    ids = list(dict.fromkeys(name for proposal in eligible for name in proposal['task_ids']))
    selected_tasks = [tasks[name] for name in ids]
    if not linked:
        progress = FACT_STATES[0]
    elif not eligible:
        progress = FACT_STATES[1]
    elif any(not proposal['task_ids'] for proposal in eligible):
        progress = FACT_STATES[2]
    else:
        progress = _progress(selected_tasks)
    return {
        'reference': row['reference'], 'kind': row['fact']['kind'],
        'fact_sha256': ref['fact_sha256'],
        'original_row_sha256': ref['row_sha256'], 'original_page_sha256': ref['page_sha256'],
        'original_stage_number': ref['stage_number'], 'original_page_file': ref['page_file'],
        'original_row_number': ref['row_number'],
        'linked_proposal_numbers': [proposal['proposal_number'] for proposal in linked],
        'investigate_proposal_numbers': [proposal['proposal_number'] for proposal in eligible],
        'linked_task_ids': ids,
        'linked_proposal_count': len(linked), 'investigate_proposal_count': len(eligible),
        'distinct_linked_task_count': len(ids), 'followup_state': progress,
        'all_linked_investigate_proposals_have_local_acceptance_declared': progress == FACT_STATES[-1],
        'original_action_resolved': False, 'execution_authorized': False,
    }


def _counts(rows, values):
    result = dict.fromkeys(values, 0)
    result.update(Counter(row['followup_state'] for row in rows))
    require(set(result) == set(values) and sum(result.values()) == len(rows),
            'Follow-up coverage population does not reconcile')
    return result


def project(request_raw, custody, custody_pin, returned, return_pin, decisions, decision_pin,
            plan, plan_pin, evidence=None, evidence_pin=None, review=None, review_pin=None):
    """Preserve selected fact, original proposal and distinct task denominators."""
    facts_rows, refs = _custody(request_raw, custody, custody_pin, returned, return_pin)
    original = _plan(decisions, decision_pin, returned, return_pin, plan, plan_pin)
    task_rows, tasks = _task_population(plan, plan_pin, evidence, evidence_pin, review, review_pin)
    proposals = [_proposal(row, planned, tasks) for row, planned in zip(original, plan['proposal_coverage'])]
    linked = {row['reference']: [] for row in facts_rows}
    for proposal in proposals:
        for name in proposal['references']:
            linked[name].append(proposal)
    selected = [_fact(row, refs[row['reference']], linked[row['reference']], tasks) for row in facts_rows]
    fact_counts = _counts(selected, FACT_STATES)
    proposal_counts = _counts(proposals, PROPOSAL_STATES)
    edge_count = sum(row['linked_proposal_count'] for row in selected)
    require(edge_count == sum(len(row['references']) for row in proposals)
            and sum(row['linked_task_count'] for row in proposals)
                == sum(len(row['proposal_numbers']) for row in task_rows),
            'Original follow-up relationship edge population differs')
    result = {
        'format': FORMAT, 'release_history_sha256': custody['release_history_sha256'],
        'release_context_chain_sha256': custody['release_context_chain_sha256'],
        'release_request_custody_sha256': custody_pin, 'release_return_sha256': return_pin,
        'release_decision_sha256': decision_pin, 'investigation_plan_sha256': plan_pin,
        'investigation_evidence_sha256': evidence_pin, 'investigation_acceptance_sha256': review_pin,
        'selected_fact_count': len(selected), 'original_proposal_count': len(proposals),
        'distinct_planned_task_count': len(task_rows),
        'fact_proposal_edge_count': edge_count,
        'proposal_task_edge_count': sum(row['linked_task_count'] for row in proposals),
        'fact_task_edge_count': sum(row['distinct_linked_task_count'] for row in selected),
        'fact_followup_state_counts': fact_counts, 'proposal_followup_state_counts': proposal_counts,
        'all_selected_facts_have_linked_local_acceptance_declared': bool(selected) and fact_counts[FACT_STATES[-1]] == len(selected),
        'all_investigate_proposals_have_linked_local_acceptance_declared': (
            any(row['declared_human_disposition'] == 'investigate' for row in proposals)
            and all(row['followup_state'] == FACT_STATES[-1] for row in proposals
                    if row['declared_human_disposition'] == 'investigate')),
        'facts': selected, 'proposals': proposals, 'tasks': task_rows,
        **dict.fromkeys(handoff.cohort.FALSE_FIELDS, False),
        'case_independence_verified': False, 'reviewer_identity_verified': False,
        'semantic_advice_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Selected fact, returned proposal and planned task populations are distinct. '
                           'The report records exact local links and declared progress. Unreferenced '
                           'facts remain in the denominator. No advice validity, actual implementation, '
                           'case independence, causal effect, business value or authority is established.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Release follow-up coverage exceeds byte budget')
    return result
