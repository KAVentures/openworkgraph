"""Lineage uses exact adjacent deltas and never inherits prior evidence."""
from collections import Counter
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from test_task_context_pilot_delivery_advisory_investigation_plan_amendment_delta import task


def sign(value, field):
    value[field] = lineage.digest({key: item for key, item in value.items() if key != field})
    return value, value[field]


def plan(tasks, marker):
    ids = [row['task_id'] for row in tasks]
    return sign({'format': lineage.PLAN_FORMAT, 'human_review_sha256': 'a' * 64,
                 'specification_sha256': lineage.digest(marker), 'task_count': len(tasks),
                 'tasks': tasks, 'declared_topological_task_order': delta._order(delta._index(tasks)),
                 'original_proposal_count': 1, 'proposal_coverage': [
                     {'proposal_number': 1, 'proposal_sha256': 'b' * 64, 'human_declaration_sha256': 'c' * 64,
                      'declared_human_disposition': 'investigate', 'references': ['r001'], 'task_ids': ids,
                      'planning_state': 'investigation_planned' if ids else 'investigation_not_planned'}],
                 'execution_authorized': False, 'external_distribution_authorized': False,
                 'resolved_original_action_count': 0}, lineage.PLAN_PIN)


def amendment(old, new, day):
    changes = delta.compare(old[0]['tasks'], new[0]['tasks'])
    counts = dict.fromkeys(delta.STATES, 0)
    counts.update(Counter(row['contract_change'] for row in changes))
    return sign({'format': lineage.AMENDMENT_FORMAT, 'human_review_sha256': 'a' * 64,
                 'previous_investigation_plan_sha256': old[1], 'current_investigation_plan_sha256': new[1],
                 'previous_specification_sha256': old[0]['specification_sha256'],
                 'current_specification_sha256': new[0]['specification_sha256'],
                 'previous_task_count': old[0]['task_count'], 'current_task_count': new[0]['task_count'],
                 'task_changes': [{**row, 'private_declared_reason': 'Private reason'} for row in changes],
                 'task_change_counts': counts, 'declared_amendment_date': day,
                 'previous_evidence_carried_forward': False, 'previous_acceptance_carried_forward': False,
                 'execution_authorized': False, 'external_distribution_authorized': False,
                 'resolved_original_action_count': 0}, lineage.AMENDMENT_PIN)


@pytest.fixture
def chain():
    plans = [plan([task('a'), task('b', ['a'])], 1), plan([task('b')], 2),
             plan([task('b'), task('c')], 3), plan([task('a'), task('b', ['a']), task('c')], 4),
             plan([task('a', title='changed'), task('b', ['a']), task('c')], 5)]
    amendments = [amendment(old, new, f'2027-01-0{n}') for n, (old, new) in enumerate(zip(plans, plans[1:]), 2)]
    return plans, amendments


def test_exact_history_retains_absences_and_reappearance(chain):
    result = lineage.project(*chain)
    assert result['version_count'] == 5
    assert result['distinct_task_id_count'] == 3
    assert result['amendment_count'] == 4
    a, b, c = result['task_histories']
    assert [row['state'] for row in a['occurrences']] == [
        'first_planned', 'removed_task', 'still_absent', 'reappeared_same_contract', 'changed_contract']
    assert a['contract_generation_count'] == 3
    assert a['occurrences'][3]['last_previously_retained_version'] == 1
    assert a['occurrences'][3]['last_previously_retained_task_sha256'] == a['occurrences'][0]['task_sha256']
    assert b['occurrences'][4]['dependency_impact'] == 'predecessor_contract_changed'
    assert b['occurrences'][4]['changed_ancestor_task_ids'] == ['a']
    assert c['occurrences'][0]['state'] == 'not_yet_planned'
    assert sum(result['task_occurrence_state_counts'].values()) == 15
    assert all(not row['previous_evidence_carried_forward'] for h in result['task_histories'] for row in h['occurrences'])
    assert not result['execution_authorized']
    assert not result['chronological_order_verified']
    assert b'Private reason' not in lineage.canonical(result)


def test_changed_contract_reappearance():
    plans = [plan([task('a')], 1), plan([], 2), plan([task('a', title='different')], 3)]
    changes = [amendment(plans[0], plans[1], '2027-01-02'), amendment(plans[1], plans[2], '2027-01-03')]
    result = lineage.project(plans, changes)
    assert result['task_histories'][0]['occurrences'][2]['state'] == 'reappeared_changed_contract'
    assert result['proposal_histories'][0]['versions'][1]['task_ids'] == []


@pytest.mark.parametrize('fault', ['missing_amendment', 'rewind', 'wrong_pin', 'wrong_link', 'wrong_delta',
                                  'backwards_date', 'source_changed', 'proposal_changed', 'carry_forward',
                                  'repeat_version', 'authority', 'bad_dependency', 'case_alias'])
def test_invalid_chain_refused(chain, fault):
    plans, amendments = deepcopy(chain)
    if fault == 'missing_amendment':
        amendments.pop()
    elif fault == 'rewind':
        amendments.reverse()
    elif fault == 'wrong_pin':
        plans[1] = (plans[1][0], '0' * 64)
    elif fault in ('wrong_link', 'wrong_delta', 'backwards_date', 'carry_forward'):
        value = amendments[1][0]
        if fault == 'wrong_link':
            value['previous_investigation_plan_sha256'] = plans[0][1]
        elif fault == 'wrong_delta':
            value['task_changes'][0]['contract_change'] = 'removed_task'
        elif fault == 'backwards_date':
            value['declared_amendment_date'] = '2027-01-01'
        else:
            value['previous_evidence_carried_forward'] = True
        amendments[1] = sign(value, lineage.AMENDMENT_PIN)
    elif fault == 'repeat_version':
        plans[1] = plans[0]
    elif fault == 'case_alias':
        plans[2] = plan([task('A')], 3)
    else:
        value = plans[1][0]
        if fault == 'source_changed':
            value['human_review_sha256'] = 'd' * 64
        elif fault == 'proposal_changed':
            value['proposal_coverage'][0]['proposal_sha256'] = 'd' * 64
        elif fault == 'authority':
            value['execution_authorized'] = True
        else:
            value['declared_topological_task_order'] = []
        plans[1] = sign(value, lineage.PLAN_PIN)
    with pytest.raises(ValueError):
        lineage.project(plans, amendments)


def test_deterministic_without_mutation(chain):
    saved = deepcopy(chain)
    result = lineage.project(*chain)
    assert result == lineage.project(*chain)
    result['task_histories'][0]['occurrences'][0]['changed_ancestor_task_ids'].append('other')
    assert chain == saved
