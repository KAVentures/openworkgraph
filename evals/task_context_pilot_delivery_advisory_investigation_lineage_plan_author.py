"""Compile explicitly declared plan edits without inventing task contracts.

The caller independently reproduces the original plan. The generated full
specification must still pass the ordinary planning and amendment evaluators.
"""
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope

FORMAT = 'openworkgraph.delivery-advisory-investigation-plan-amendment-intent.v1'
PLAN_FORMAT = 'openworkgraph.delivery-advisory-investigation-plan.v1'
PLAN_PIN = 'advisory_investigation_plan_sha256'
SPEC = 'openworkgraph.delivery-advisory-investigation-plan-spec.v1'
RECEIPT = 'openworkgraph.delivery-advisory-investigation-plan-amendment-authoring.v1'
PIN = 'advisory_investigation_plan_amendment_authoring_sha256'
OPERATIONS = ('add', 'replace', 'remove')
POLICIES = ('require_exact_prior_task_contracts', 'allow_explicit_task_amendments')
MAX_INTENT_BYTES = 512 * 1024
MAX_SPEC_BYTES = 256 * 1024
require = scope.require
canonical = scope.canonical
digest = scope.digest
exact = scope.exact


def _reason(value):
    require(isinstance(value, str) and 1 <= len(value) <= 2000 and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Explicit bounded private amendment reason required')
    return value


def _contract(row):
    exact(row, delta.TASK_KEYS)
    delta.decision._reviewer(row['task_id'])
    require(isinstance(row['depends_on'], list), 'Explicit predecessor population required')
    return deepcopy(row)


def _spec(plan, expected):
    require(isinstance(plan, dict) and scope.facts.pin(expected) and plan.get(PLAN_PIN) == expected
            and plan['format'] == PLAN_FORMAT
            and digest({key: value for key, value in plan.items() if key != PLAN_PIN}) == expected
            and plan.get('execution_authorized') is False
            and plan.get('external_distribution_authorized') is False,
            'Independent exact original retained plan required')
    rows = plan['tasks']
    original = delta._index(rows)
    require(len(original) == plan['task_count'] and delta._order(original) == plan['declared_topological_task_order']
            and scope.facts.pin(plan['human_review_sha256']) and scope.facts.pin(plan['template_sha256']),
            'Original retained plan task population or template differs')
    value = {'format': SPEC, 'human_review_sha256': plan['human_review_sha256'],
             'template_sha256': plan['template_sha256'],
             'tasks': [deepcopy(original[row['task_id']][0]) for row in rows]}
    require(digest(value) == plan['specification_sha256'] and len(canonical(value)) <= MAX_SPEC_BYTES,
            'Retained plan does not reproduce original specification identity')
    return value, original


def _intent(value, expected):
    exact(value, ('format', 'scope_sha256', 'previous_plan_sha256', 'previous_specification_sha256',
                  'reviewer_label', 'declared_amendment_date', 'policy', 'private_overall_reason', 'task_edits'))
    require(scope.facts.pin(expected) and digest(value) == expected and len(canonical(value)) <= MAX_INTENT_BYTES
            and value['format'] == FORMAT and value['policy'] in POLICIES
            and all(scope.facts.pin(value[key]) for key in ('scope_sha256', 'previous_plan_sha256',
                                                         'previous_specification_sha256')),
            'Independent exact plan amendment intent required')
    delta.decision._reviewer(value['reviewer_label'])
    day = value['declared_amendment_date']
    require(isinstance(day, str) and len(day) == 10 and date.fromisoformat(day).isoformat() == day,
            'Explicit canonical declared amendment date required')
    _reason(value['private_overall_reason'])
    rows = value['task_edits']
    require(isinstance(rows, list) and 1 <= len(rows) <= 2 * delta.MAX_TASKS,
            'Explicit bounded nonempty task edits required')
    seen = set()
    for row in rows:
        exact(row, ('operation', 'task_id', 'previous_task_sha256', 'task', 'private_reason'))
        name = delta.decision._reviewer(row['task_id'])
        operation = row['operation']
        require(operation in OPERATIONS and name.casefold() not in seen,
                'Unknown or duplicate task edit identity')
        seen.add(name.casefold())
        _reason(row['private_reason'])
        if operation == 'add':
            require(row['previous_task_sha256'] is None, 'New task cannot bind a previous task digest')
        else:
            require(scope.facts.pin(row['previous_task_sha256']) and value['policy'] == POLICIES[1],
                    'Changing a prior task requires exact digest and explicit amendment policy')
        if operation == 'remove':
            require(row['task'] is None, 'Removed task cannot specify a replacement contract')
        else:
            contract = _contract(row['task'])
            require(contract['task_id'] == name, 'Replacement task identity differs')
    return rows


def project(scope_pin, plan, plan_pin, value, expected):
    """Produce a full prospective specification, exact change population and private reasons."""
    previous, original = _spec(plan, plan_pin)
    edits = _intent(value, expected)
    require(scope.facts.pin(scope_pin) and value['scope_sha256'] == scope_pin
            and value['previous_plan_sha256'] == plan_pin
            and value['previous_specification_sha256'] == digest(previous),
            'Intent differs from the exact current scope and plan specification')
    current = {name: deepcopy(row[0]) for name, row in original.items()}
    reasons = {}
    for edit in edits:
        name, operation = edit['task_id'], edit['operation']
        old = original.get(name)
        if operation == 'add':
            require(old is None, 'New task identity already exists')
            current[name] = _contract(edit['task'])
        else:
            require(old is not None and edit['previous_task_sha256'] == old[1],
                    'Task edit is stale or does not bind an original task')
            if operation == 'remove':
                del current[name]
            else:
                current[name] = _contract(edit['task'])
                require(digest(current[name]) != old[1], 'Replacement must change the exact task contract')
        reasons[name] = edit['private_reason']
    # Python preserves dictionary insertion order: untouched and replaced
    # tasks remain in their original positions; new tasks append in edit order.
    specification = {**previous, 'tasks': list(current.values())}
    pin = digest(specification)
    require(pin != digest(previous) and len(canonical(specification)) <= MAX_SPEC_BYTES,
            'Amended specification must differ and fit the original plan byte bound')
    changes = delta.compare(plan['tasks'], [{**row, 'task_sha256': digest(row)} for row in current.values()])
    changed = {row['task_id'] for row in changes if row['contract_change'] != delta.STATES[0]}
    require(changed == set(reasons), 'Every changed task contract requires one explicit reason')
    receipt = {'format': RECEIPT, 'scope_sha256': scope_pin, 'intent_sha256': expected,
               'previous_plan_sha256': plan_pin, 'previous_specification_sha256': digest(previous),
               'current_specification_sha256': pin, 'task_edit_count': len(edits),
               'previous_task_count': len(original), 'current_task_count': len(current), 'task_changes': changes,
               'full_plan_semantics_verified': False, 'amendment_applied': False,
               'previous_evidence_carried_forward': False, 'previous_acceptance_carried_forward': False,
               'execution_authorized': False, 'external_distribution_authorized': False,
               'resolved_original_action_count': 0}
    receipt[PIN] = digest(receipt)
    return specification, reasons, receipt
