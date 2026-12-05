"""Exact task-contract changes and dependency impact for plan amendments.

Callers independently verify both complete plans. This pure comparison
never carries forward evidence, acceptance, or authorization into a new
plan. Task-contract identity is distinct from full-plan identity.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

TASK_KEYS = ('task_id', 'proposal_numbers', 'depends_on', 'mode', 'title',
             'objective', 'owner_label', 'independent_reviewer_label', 'due_date',
             'required_artifacts', 'criteria', 'stop_conditions')
STATES = ('unchanged_contract', 'changed_contract', 'new_task', 'removed_task')
IMPACTS = ('unchanged_contract', 'changed_contract', 'new_task', 'removed_task',
           'predecessor_contract_changed')
MAX_TASKS = 64
MAX_DEPENDENCIES = 16
require = facts.require
digest = decision.digest


def _index(rows):
    require(isinstance(rows, list) and len(rows) <= MAX_TASKS,
            'Explicit bounded task-contract population required')
    result = {}
    aliases = set()
    for row in rows:
        require(isinstance(row, dict) and all(key in row for key in TASK_KEYS),
                'Complete original task contract required')
        task = {key: deepcopy(row[key]) for key in TASK_KEYS}
        name = decision._reviewer(task['task_id'])
        require(name.casefold() not in aliases and facts.pin(row.get('task_sha256'))
                and digest(task) == row['task_sha256'],
                'Duplicate task alias or inconsistent original task digest')
        aliases.add(name.casefold())
        deps = task['depends_on']
        require(isinstance(deps, list) and len(deps) <= MAX_DEPENDENCIES,
                'Explicit bounded predecessor population required')
        for dep in deps:
            decision._reviewer(dep)
        require(len(set(deps)) == len(deps) and name not in deps,
                'Duplicate or self predecessor')
        result[name] = (task, row['task_sha256'])
    for task, _ in result.values():
        require(set(task['depends_on']) <= set(result), 'Unknown original predecessor')
    return result


def _order(index):
    pending = list(index)
    emitted = set()
    result = []
    while pending:
        ready = [name for name in pending if set(index[name][0]['depends_on']) <= emitted]
        require(bool(ready), 'Original task dependency cycle')
        for name in ready:
            emitted.add(name)
            pending.remove(name)
            result.append(name)
    return result


def _contract_change(name, previous, current):
    left, right = previous.get(name), current.get(name)
    if left is None:
        state = STATES[2]
    elif right is None:
        state = STATES[3]
    elif left == right:
        state = STATES[0]
    else:
        require(left[1] != right[1], 'Equal task digest has different task contract')
        state = STATES[1]
    fields = [key for key in TASK_KEYS if left is not None and right is not None
              and left[0][key] != right[0][key]]
    return {'task_id': name, 'contract_change': state,
            'previous_task_sha256': left[1] if left is not None else None,
            'current_task_sha256': right[1] if right is not None else None,
            'changed_contract_fields': fields,
            'previous_predecessors': list(left[0]['depends_on']) if left is not None else None,
            'current_predecessors': list(right[0]['depends_on']) if right is not None else None}


def compare(previous_tasks, current_tasks):
    """Preserve removed tasks and propagate changed predecessor identities.

    Output order is previous task order followed by newly declared tasks.
    Dependency effects are calculated over the exact current graph. The
    previous graph must also be valid. Case-only identifier renames are
    refused instead of treating them as unrelated remove/add operations.
    """
    previous, current = _index(previous_tasks), _index(current_tasks)
    _order(previous)
    order = _order(current)
    old_aliases = {name.casefold(): name for name in previous}
    require(all(old_aliases.get(name.casefold(), name) == name for name in current),
            'Case-only task identifier rename is ambiguous')
    names = [*previous, *(name for name in current if name not in previous)]
    rows = {name: _contract_change(name, previous, current) for name in names}
    impacts = {}
    for name in order:
        row = rows[name]
        affected = {ancestor for dep in current[name][0]['depends_on']
                    for ancestor in impacts[dep]}
        if row['contract_change'] != STATES[0]:
            affected.add(name)
        impacts[name] = affected
    for name in names:
        row = rows[name]
        state = row['contract_change']
        predecessors = sorted(impacts.get(name, set()) - {name})
        row['changed_ancestor_task_ids'] = predecessors
        row['dependency_impact'] = IMPACTS[-1] if state == STATES[0] and predecessors else state
        row['requires_new_plan_evidence_declaration'] = name in current
        row['prior_evidence_carried_forward'] = False
        row['prior_acceptance_carried_forward'] = False
        row['execution_authorized'] = False
    return [rows[name] for name in names]
