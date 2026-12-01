"""Human triage remains distinct from accepting evidence or executing a task."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_worklist_advice_review as review
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange import material


def sign(value, key):
    value[key] = review.digest({k: v for k, v in value.items() if k != key})
    return value, value[key]


def base():
    args = material()
    report = exchange.review(*args)
    report.update(scope_sha256='1'*64, retained_exchange_sha256='2'*64)
    report, pin = sign(report, exchange.PIN)
    return report, pin, args[0], args[1]


def declared():
    args = base()
    value = review.declaration(*args, 'human-reviewer')
    value['tasks'][0].update(state='inspect_locally', declared_review_date='2027-01-03', private_note='Private review reason')
    return args, value, review.digest(value)


def test_exact_human_review_without_semantic_acceptance():
    args, value, pin = declared()
    result = review.project(*args, value, pin)
    assert result['review_state_counts']['inspect_locally'] == 1
    assert result['review_state_counts']['pending'] == 1
    assert not result['all_selected_advice_reviewed']
    assert not result['reviewer_identity_verified'] and not result['execution_authorized']
    assert b'Private review reason' not in review.canonical(result)
    assert b'Inspect missing evidence' not in review.canonical(result)
    assert result['tasks'][0]['original_task']['task_id'] == 'private-b'


@pytest.mark.parametrize('which', ['scope', 'return', 'worklist', 'reviewer', 'missing', 'duplicate', 'task_pin',
    'advice_pin', 'pending_metadata', 'missing_note', 'date', 'state', 'authority', 'pin'])
def test_invalid_declaration_refused(which):
    args, value, pin = declared()
    row = value['tasks'][0]
    if which == 'scope': value['scope_sha256'] = '0'*64
    elif which == 'return': value['return_report_sha256'] = '0'*64
    elif which == 'worklist': value['worklist_sha256'] = '0'*64
    elif which == 'reviewer': value['private_reviewer_label'] = '../reviewer'
    elif which == 'missing': value['tasks'].pop()
    elif which == 'duplicate': value['tasks'][1] = deepcopy(row)
    elif which == 'task_pin': row['task_sha256'] = '0'*64
    elif which == 'advice_pin': row['untrusted_advice_sha256'] = '0'*64
    elif which == 'pending_metadata': value['tasks'][1]['private_note'] = 'unexpected'
    elif which == 'missing_note': row['private_note'] = None
    elif which == 'date': row['declared_review_date'] = '2027-02-30'
    elif which == 'state': row['state'] = 'execute'
    elif which == 'authority': row['execution_authorized'] = True
    with pytest.raises(ValueError):
        review.project(*args, value, '0'*64 if which == 'pin' else review.digest(value))


def compare(kind):
    args, value, pin = declared()
    result = review.project(*args, value, pin)
    current = deepcopy(args[2])
    scope_pin = args[0]['scope_sha256'] if kind == 'exact_original_scope' else '3'*64
    if kind == 'current_worklist_changed': current['lineage_progress_sha256'] = '4'*64
    elif kind in review.FRESHNESS_STATES[3:]:
        current['current_plan_sha256'] = '5'*64
        current['lineage_progress_sha256'] = '4'*64
        if kind == 'task_contract_changed': current['tasks'][1]['task_sha256'] = '6'*64
        elif kind == 'task_not_in_current_plan':
            current['tasks'].pop()
            current['current_planned_task_count'] = 2
            current['tasks_without_current_local_acceptance_count'] = 2
            current['local_operation_counts'][exchange.ACTIONS[3]] = 2
    current, cp = sign(current, exchange.WORKLIST_PIN)
    return (*args, result, result[review.PIN], scope_pin, current, cp)


@pytest.mark.parametrize('kind', review.FRESHNESS_STATES)
def test_freshness_never_inherits_a_prior_review(kind):
    args = compare(kind)
    result = review.freshness(*args)
    assert result['freshness_counts'][kind] >= 1
    assert not result['prior_review_carried_forward'] and not result['chronological_order_verified']
    assert all(row['fresh_human_review_required'] is (kind != review.FRESHNESS_STATES[0]) for row in result['tasks'])
    assert not result['execution_authorized']


def test_incompatible_same_scope_or_plan_rejected():
    args = list(compare('task_contract_changed'))
    args[6] = args[0]['scope_sha256']
    with pytest.raises(ValueError): review.freshness(*args)
    args = list(compare('task_contract_changed'))
    args[-2]['current_plan_sha256'] = args[2]['current_plan_sha256']
    args[-2], args[-1] = sign(args[-2], exchange.WORKLIST_PIN)
    with pytest.raises(ValueError): review.freshness(*args)


def test_determinism_and_no_mutation():
    args = compare('new_plan_same_contract')
    saved = deepcopy(args)
    result = review.freshness(*args)
    assert result == review.freshness(*args)
    result['tasks'].clear()
    assert args == saved
