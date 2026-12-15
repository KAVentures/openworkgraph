"""Explicit amendments between two independently retained investigation plans.

Both plans must be reproducible from the same exact original human review.
Every previous proposal remains in the denominator. Task additions,
removals and changed contracts require explicit local reasons. Previous
evidence and acceptance are not automatically carried into the new plan.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from . import task_context_pilot_delivery_advisory_investigation_release_decision as release

TEMPLATE = 'openworkgraph.delivery-advisory-investigation-amendment-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-investigation-amendment-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-amendment.v1'
TEMPLATE_PIN = 'advisory_investigation_amendment_template_sha256'
PIN = 'advisory_investigation_amendment_sha256'
POLICIES = ('require_exact_prior_task_contracts', 'allow_explicit_task_amendments')
MAX_DECLARATION_BYTES = 512 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
MAX_REASON = 2000
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact


def _plan(source, source_pin, report, expected):
    require(isinstance(report, dict) and planning.pin(expected)
            and report.get(planning.PIN) == expected
            and report['human_review_sha256'] == source_pin,
            'Independent retained original investigation plan digest required')
    spec = planning.specification(source, source_pin)
    spec['tasks'] = [{key: deepcopy(row[key]) for key in planning.TASK_KEYS} for row in report['tasks']]
    result = planning.project(source, source_pin, spec, digest(spec))
    require(result == report and result[planning.PIN] == expected,
            'Original retained investigation plan differs from exact recomputation')
    return result


def _proposal(left, right):
    require(left['proposal_number'] == right['proposal_number']
            and left['proposal_sha256'] == right['proposal_sha256']
            and left['human_declaration_sha256'] == right['human_declaration_sha256']
            and left['declared_human_disposition'] == right['declared_human_disposition']
            and left['references'] == right['references'],
            'Amendment cannot change the original human proposal population')
    before, after = left['task_ids'], right['task_ids']
    return {
        'proposal_number': left['proposal_number'], 'proposal_sha256': left['proposal_sha256'],
        'human_declaration_sha256': left['human_declaration_sha256'],
        'declared_human_disposition': left['declared_human_disposition'],
        'previous_planning_state': left['planning_state'], 'current_planning_state': right['planning_state'],
        'previous_task_ids': list(before), 'current_task_ids': list(after),
        'added_task_ids': [name for name in after if name not in before],
        'removed_task_ids': [name for name in before if name not in after],
        'original_action_resolved': False, 'execution_authorized': False,
    }


def template(source, source_pin, previous, previous_pin, current, current_pin):
    """Freeze exact plan change population without interpreting author intent."""
    require(previous_pin != current_pin, 'A plan amendment requires distinct original plan digests')
    left = _plan(source, source_pin, previous, previous_pin)
    right = _plan(source, source_pin, current, current_pin)
    require(len(left['proposal_coverage']) == len(right['proposal_coverage']),
            'Original proposal population differs')
    tasks = delta.compare(left['tasks'], right['tasks'])
    proposals = [_proposal(a, b) for a, b in zip(left['proposal_coverage'], right['proposal_coverage'])]
    result = {
        'format': TEMPLATE, 'human_review_sha256': source_pin,
        'previous_investigation_plan_sha256': previous_pin,
        'current_investigation_plan_sha256': current_pin,
        'previous_specification_sha256': left['specification_sha256'],
        'current_specification_sha256': right['specification_sha256'],
        'original_proposal_count': len(proposals),
        'previous_task_count': left['task_count'], 'current_task_count': right['task_count'],
        'task_change_row_count': len(tasks), 'task_changes': tasks, 'proposal_changes': proposals,
        'previous_declared_topological_task_order': list(left['declared_topological_task_order']),
        'current_declared_topological_task_order': list(right['declared_topological_task_order']),
        'task_population_order_changed': [row['task_id'] for row in left['tasks']]
            != [row['task_id'] for row in right['tasks']],
        'execution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[TEMPLATE_PIN] = digest(result)
    return result


def _header(row):
    return {key: deepcopy(row[key]) for key in ('task_id', 'contract_change',
            'previous_task_sha256', 'current_task_sha256')}


def declaration(source, source_pin, previous, previous_pin, current, current_pin,
                reviewer_label, declared_date, policy):
    original = template(source, source_pin, previous, previous_pin, current, current_pin)
    planning.identifier(reviewer_label)
    planning.day(declared_date)
    require(policy in POLICIES, 'Explicit plan amendment policy required')
    return {
        'format': DECLARATION, 'template_sha256': original[TEMPLATE_PIN],
        'human_review_sha256': source_pin,
        'previous_investigation_plan_sha256': previous_pin,
        'current_investigation_plan_sha256': current_pin,
        'private_reviewer_label': reviewer_label, 'declared_amendment_date': declared_date,
        'policy': policy, 'private_overall_reason': None,
        'task_changes': [{**_header(row), 'private_reason': None} for row in original['task_changes']],
    }


def _text(value):
    planning.text(value, MAX_REASON)
    require(all(not 0xD800 <= ord(c) <= 0xDFFF for c in value),
            'Invalid private amendment reason text')
    return value


def project(source, source_pin, previous, previous_pin, current, current_pin, value, declaration_pin):
    original = template(source, source_pin, previous, previous_pin, current, current_pin)
    exact(value, ('format', 'template_sha256', 'human_review_sha256',
                  'previous_investigation_plan_sha256', 'current_investigation_plan_sha256',
                  'private_reviewer_label', 'declared_amendment_date', 'policy',
                  'private_overall_reason', 'task_changes'))
    require(planning.pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION_BYTES
            and value['format'] == DECLARATION and value['template_sha256'] == original[TEMPLATE_PIN]
            and value['human_review_sha256'] == source_pin
            and value['previous_investigation_plan_sha256'] == previous_pin
            and value['current_investigation_plan_sha256'] == current_pin,
            'Independent exact original plan amendment declaration required')
    reviewer = planning.identifier(value['private_reviewer_label'])
    day = planning.day(value['declared_amendment_date'])
    policy = value['policy']
    require(policy in POLICIES, 'Unknown declared plan amendment policy')
    if source['format'] == release.FORMAT:
        dates = [row['declared_review_date'] for row in source['proposals']
                 if row['declared_review_date'] is not None]
        require(not dates or day >= max(dates), 'Amendment predates an original declared release review')
    reason = _text(value['private_overall_reason'])
    changes = value['task_changes']
    require(isinstance(changes, list) and len(changes) == len(original['task_changes']),
            'Every exact task change requires an explicit declaration row')
    results = []
    for row, expected in zip(changes, original['task_changes']):
        header = _header(expected)
        exact(row, (*header, 'private_reason'))
        require(all(row[key] == item for key, item in header.items()),
                'Original task amendment identity or change state differs')
        state = expected['contract_change']
        if policy == POLICIES[0]:
            require(state not in (delta.STATES[1], delta.STATES[3]),
                    'Strict amendment policy forbids modifying or removing prior task contracts')
        if state == delta.STATES[0]:
            require(row['private_reason'] is None, 'Unchanged contract cannot declare a task change reason')
        else:
            _text(row['private_reason'])
        results.append({**deepcopy(expected), 'private_declared_reason': row['private_reason']})
    counts = dict.fromkeys(delta.STATES, 0)
    counts.update(Counter(row['contract_change'] for row in results))
    impacts = dict.fromkeys(delta.IMPACTS, 0)
    impacts.update(Counter(row['dependency_impact'] for row in results))
    require(counts[delta.STATES[0]] + counts[delta.STATES[1]] + counts[delta.STATES[3]]
            == original['previous_task_count']
            and counts[delta.STATES[0]] + counts[delta.STATES[1]] + counts[delta.STATES[2]]
            == original['current_task_count'],
            'Exact amended task populations do not reconcile')
    result = {
        **{key: deepcopy(item) for key, item in original.items()
           if key not in ('format', 'task_changes', TEMPLATE_PIN)},
        'format': FORMAT, 'template_sha256': original[TEMPLATE_PIN],
        'declaration_sha256': declaration_pin, 'private_reviewer_label': reviewer,
        'declared_amendment_date': day, 'policy': policy, 'private_overall_reason': reason,
        'task_change_counts': counts, 'dependency_impact_counts': impacts,
        'task_changes': results,
        'unchanged_contracts_requiring_new_plan_evidence_declaration_count': counts[delta.STATES[0]],
        'previous_task_contracts_preserved': counts[delta.STATES[1]] == counts[delta.STATES[3]] == 0,
        'previous_evidence_carried_forward': False, 'previous_acceptance_carried_forward': False,
        'reviewer_identity_verified': False, 'chronological_order_verified': False,
        'semantic_advice_verified': False, 'actual_task_execution_verified': False,
        'business_outcome_verified': False, 'causal_effect_established': False,
        'production_deployment_approved': False, 'external_distribution_authorized': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
        'interpretation': ('Explicit local task amendment over the same original human review. '
                           'Even unchanged task contracts require new plan-bound evidence declarations. '
                           'Previous evidence and acceptance are not automatically carried forward.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private plan amendment exceeds byte budget')
    return result
