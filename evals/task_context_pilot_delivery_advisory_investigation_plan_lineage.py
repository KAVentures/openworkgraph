"""Bounded lineage of independently reproduced investigation plan amendments.

The caller verifies every plan and amendment against retained original
specifications and declarations. This projection checks exact logical pins,
links and task-contract deltas, preserving removed and reappearing tasks.
It never transfers evidence or acceptance between versions.
"""
from collections import Counter
from copy import deepcopy
from datetime import date

from . import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

PLAN_FORMAT = 'openworkgraph.delivery-advisory-investigation-plan.v1'
PLAN_PIN = 'advisory_investigation_plan_sha256'
AMENDMENT_FORMAT = 'openworkgraph.delivery-advisory-investigation-amendment.v1'
AMENDMENT_PIN = 'advisory_investigation_amendment_sha256'
FORMAT = 'openworkgraph.delivery-advisory-investigation-plan-lineage.v1'
PIN = 'advisory_investigation_plan_lineage_sha256'
MAX_VERSIONS = 12
MAX_REPORT_BYTES = 4 * 1024 * 1024
STATES = ('not_yet_planned', 'first_planned', 'unchanged_contract', 'changed_contract',
          'removed_task', 'still_absent', 'reappeared_same_contract', 'reappeared_changed_contract')
require = facts.require
digest = decision.digest
canonical = decision.canonical


def _pinned(value, expected, field, format_name):
    require(isinstance(value, dict) and facts.pin(expected) and value.get(field) == expected
            and value['format'] == format_name
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and value.get('execution_authorized') is False
            and value.get('external_distribution_authorized') is False
            and type(value.get('resolved_original_action_count')) is int
            and value['resolved_original_action_count'] == 0,
            'Independent exact unresolved lineage source required')


def _plan(value, pin, source_pin):
    _pinned(value, pin, PLAN_PIN, PLAN_FORMAT)
    require(value['human_review_sha256'] == source_pin and facts.pin(value['specification_sha256']),
            'Every lineage plan must bind the same original review')
    tasks = delta._index(value['tasks'])
    require(value['task_count'] == len(tasks)
            and value['declared_topological_task_order'] == delta._order(tasks),
            'Original plan task population or dependency order differs')
    proposals = value['proposal_coverage']
    require(isinstance(proposals, list) and len(proposals) == value['original_proposal_count']
            and len(proposals) <= decision.MAX_PROPOSALS, 'Original proposal population differs')
    identity = []
    for number, row in enumerate(proposals, 1):
        require(type(row['proposal_number']) is int and row['proposal_number'] == number
                and facts.pin(row['proposal_sha256']) and facts.pin(row['human_declaration_sha256'])
                and row['declared_human_disposition'] in decision.STATES,
                'Original proposal identity differs')
        linked = [name for name, (task, _) in tasks.items() if number in task['proposal_numbers']]
        state = row['declared_human_disposition']
        expected = {'pending': 'pending_human_declaration', 'need_more_context': 'more_context_declared',
                    'decline': 'declined'}.get(state, 'investigation_planned' if linked else 'investigation_not_planned')
        require(row['task_ids'] == linked and row['planning_state'] == expected
                and (state == 'investigate' or not linked), 'Original proposal task coverage differs')
        identity.append({key: deepcopy(row[key]) for key in ('proposal_number', 'proposal_sha256',
                         'human_declaration_sha256', 'declared_human_disposition', 'references')})
    for task, _ in tasks.values():
        require(isinstance(task['proposal_numbers'], list) and bool(task['proposal_numbers'])
                and all(type(n) is int and 1 <= n <= len(proposals) for n in task['proposal_numbers'])
                and len(set(task['proposal_numbers'])) == len(task['proposal_numbers']),
                'Original task has invalid proposal membership')
    return tasks, identity


def _amendment(value, pin, source_pin, old, new):
    _pinned(value, pin, AMENDMENT_PIN, AMENDMENT_FORMAT)
    require(value['human_review_sha256'] == source_pin
            and value['previous_investigation_plan_sha256'] == old[PLAN_PIN]
            and value['current_investigation_plan_sha256'] == new[PLAN_PIN]
            and value['previous_specification_sha256'] == old['specification_sha256']
            and value['current_specification_sha256'] == new['specification_sha256']
            and value.get('previous_evidence_carried_forward') is False
            and value.get('previous_acceptance_carried_forward') is False,
            'Amendment does not bind adjacent exact plans')
    changes = delta.compare(old['tasks'], new['tasks'])
    rows = value['task_changes']
    require(isinstance(rows, list) and len(rows) == len(changes), 'Amendment task population differs')
    for row, expected in zip(rows, changes):
        require({key: item for key, item in row.items() if key != 'private_declared_reason'} == expected,
                'Amendment task change differs from exact adjacent plan delta')
    require(value['task_change_counts'] == dict(Counter({**dict.fromkeys(delta.STATES, 0),
                    **Counter(row['contract_change'] for row in changes)}))
            and value['previous_task_count'] == old['task_count']
            and value['current_task_count'] == new['task_count'], 'Amendment task counts differ')
    day = value['declared_amendment_date']
    require(isinstance(day, str) and len(day) == 10 and date.fromisoformat(day).isoformat() == day,
            'Canonical declared amendment date required')
    return changes, day


def _history(name, inventories, transitions, plan_pins):
    occurrences = []
    last_pin = None
    last_version = None
    generation = 0
    for number, (inventory, plan_pin) in enumerate(zip(inventories, plan_pins), 1):
        current = inventory.get(name)
        previous = inventories[number - 2].get(name) if number > 1 else None
        change = transitions[number - 2].get(name) if number > 1 else None
        if current is None:
            state = STATES[0] if last_pin is None else STATES[4] if previous is not None else STATES[5]
            current_pin = None
        else:
            current_pin = current[1]
            if last_pin is None:
                state = STATES[1]
            elif previous is None:
                state = STATES[6] if last_pin == current_pin else STATES[7]
            else:
                state = STATES[2] if previous[1] == current_pin else STATES[3]
            if previous is None or previous[1] != current_pin:
                generation += 1
        occurrences.append({'version_number': number, 'investigation_plan_sha256': plan_pin,
                            'task_sha256': current_pin, 'state': state,
                            'contract_generation': generation if current is not None else None,
                            'last_previously_retained_version': last_version,
                            'last_previously_retained_task_sha256': last_pin,
                            'dependency_impact': change['dependency_impact'] if change else None,
                            'changed_ancestor_task_ids': list(change['changed_ancestor_task_ids']) if change else [],
                            'requires_version_bound_evidence': current is not None,
                            'previous_evidence_carried_forward': False,
                            'previous_acceptance_carried_forward': False})
        if current is not None:
            last_pin, last_version = current_pin, number
    return {'task_id': name, 'retained_version_count': sum(row['task_sha256'] is not None for row in occurrences),
            'contract_generation_count': generation, 'occurrences': occurrences}


def project(plans, amendments):
    """Use explicit ordered (report, independent pin) pairs, not discovered files."""
    require(isinstance(plans, (tuple, list)) and 2 <= len(plans) <= MAX_VERSIONS
            and isinstance(amendments, (tuple, list)) and len(amendments) == len(plans) - 1,
            'Explicit bounded contiguous plan and amendment chain required')
    require(all(isinstance(pair, (tuple, list)) and len(pair) == 2 for pair in (*plans, *amendments)),
            'Each lineage source requires a report and independent digest')
    pins = [pin for _, pin in plans]
    require(all(facts.pin(pin) for pin in pins) and len(set(pins)) == len(pins),
            'Repeated exact plan versions are not a distinct amendment chain')
    source_pin = plans[0][0]['human_review_sha256']
    require(facts.pin(source_pin), 'Original human review digest required')
    inventories, identities, names, aliases = [], [], [], {}
    for value, pin in plans:
        inventory, identity = _plan(value, pin, source_pin)
        require(not identities or identity == identities[0], 'Original human proposal population changed')
        inventories.append(inventory)
        identities.append(identity)
        for name in inventory:
            require(aliases.get(name.casefold(), name) == name, 'Ambiguous task alias across plan versions')
            aliases[name.casefold()] = name
            if name not in names:
                names.append(name)
    transitions, version_rows = [], []
    previous_day = None
    for index, (value, pin) in enumerate(plans):
        row = {'version_number': index + 1, 'investigation_plan_sha256': pin,
               'specification_sha256': value['specification_sha256'], 'task_count': value['task_count'],
               'amendment_sha256': None, 'declared_amendment_date': None,
               'task_change_counts': None}
        if index:
            report, report_pin = amendments[index - 1]
            changes, day = _amendment(report, report_pin, source_pin, plans[index - 1][0], value)
            require(previous_day is None or previous_day <= day, 'Declared amendment dates move backwards')
            previous_day = day
            transitions.append({change['task_id']: change for change in changes})
            row.update(amendment_sha256=report_pin, declared_amendment_date=day,
                       task_change_counts=deepcopy(report['task_change_counts']))
        version_rows.append(row)
    histories = [_history(name, inventories, transitions, pins) for name in names]
    proposals = [{**identity, 'versions': [
        {'version_number': n, 'planning_state': value['proposal_coverage'][i]['planning_state'],
         'task_ids': list(value['proposal_coverage'][i]['task_ids'])}
        for n, (value, _) in enumerate(plans, 1)]} for i, identity in enumerate(identities[0])]
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(row['state'] for history in histories for row in history['occurrences']))
    require(sum(counts.values()) == len(names) * len(plans), 'Lineage occurrence denominator differs')
    result = {'format': FORMAT, 'human_review_sha256': source_pin, 'version_count': len(plans),
              'amendment_count': len(amendments), 'distinct_task_id_count': len(names),
              'original_proposal_count': len(proposals), 'task_occurrence_state_counts': counts,
              'versions': version_rows, 'task_histories': histories, 'proposal_histories': proposals,
              'previous_evidence_carried_forward': False, 'previous_acceptance_carried_forward': False,
              'chronological_order_verified': False, 'historical_completeness_verified': False,
              'business_outcome_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Plan lineage exceeds private byte budget')
    return result
