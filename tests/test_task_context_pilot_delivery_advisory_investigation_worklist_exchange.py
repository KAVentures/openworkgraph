"""Minimize selected task context and bind all untrusted advice to exact custody."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange


def source():
    rows = []
    for name, deps in [('private-a', []), ('private-b', ['private-a']), ('private-c', ['private-b'])]:
        rows.append({'task_id': name, 'task_sha256': exchange.digest(name), 'depends_on': deps,
                     'current_version_evidence_sha256': None, 'current_version_acceptance_sha256': None,
                     'progress_state': exchange.STATES[0], 'suggested_local_operation': exchange.ACTIONS[3],
                     'predecessors_without_current_declared_criteria_met': deps,
                     'predecessors_without_current_local_acceptance': deps,
                     'earlier_acceptance_exists_but_current_version_not_accepted': False,
                     'required_artifact_count': 1, 'retained_artifact_count': None,
                     'private_unselected_field': '/secret/path', 'execution_authorized': False})
    value = {'format': exchange.WORKLIST, 'lineage_progress_sha256': 'a' * 64, 'current_plan_sha256': 'b' * 64,
             'current_evidence_sha256': None, 'current_acceptance_sha256': None, 'tasks': rows,
             'current_planned_task_count': 3, 'tasks_without_current_local_acceptance_count': 3,
             'local_operation_counts': {**dict.fromkeys(exchange.ACTIONS, 0), exchange.ACTIONS[3]: 3},
             **dict.fromkeys(('prior_evidence_carried_forward', 'prior_acceptance_carried_forward',
                              'actual_task_execution_verified', 'production_deployment_approved', 'business_outcome_verified',
                              'execution_authorized', 'external_distribution_authorized'), False)}
    value[exchange.WORKLIST_PIN] = exchange.digest(value)
    return value


def material():
    report = source()
    pin = report[exchange.WORKLIST_PIN]
    envelope, custody = exchange.prepare(report, pin, ['private-c', 'private-b'], '1' * 32)
    response = {'format': exchange.RETURN, 'packet_bytes_sha256': envelope['packet_bytes_sha256'],
                'dispositions': [{'reference': ref, 'advice': exchange.ADVICE[0], 'priority': 'first',
                                  'rationale': 'Inspect missing evidence', 'uncertainty': 'Incomplete context'}
                                 for ref in ('t002', 't001')]}
    return [report, pin, envelope, custody, custody[exchange.CUSTODY_PIN], response, exchange.digest(response)]


def test_minimized_packet_preserves_selection_scope_and_digest():
    report, pin, envelope, custody, cp, response, rp = material()
    packet = envelope['packet']
    assert envelope['packet_bytes_sha256'] == sha256(exchange.canonical(packet)).hexdigest()
    assert packet['observations'][0]['unselected_predecessor_count'] == 1
    assert packet['observations'][1]['selected_predecessor_references'] == ['t001']
    assert packet['observations'][0]['retained_artifact_count'] is None
    assert packet['selected_task_count'] == 2 and packet['total_current_task_count'] == 3
    raw = exchange.canonical(envelope)
    for secret in ('private-a', 'private-b', 'private-c', '/secret/path', 'a' * 64, 'b' * 64, pin):
        assert secret.encode() not in raw
    assert custody['mapping'][0]['task_id'] == 'private-b'
    result = exchange.review(report, pin, envelope, custody, cp, response, rp)
    assert [row['untrusted_advice']['reference'] for row in result['dispositions']] == ['t001', 't002']
    assert result['dispositions'][0]['original_task']['task_id'] == 'private-b'
    assert not result['semantic_advice_verified'] and not result['execution_authorized']


@pytest.mark.parametrize('selection,challenge,budget', [([], '1'*32, 65536), (['private-a','private-a'], '1'*32, 65536),
    (['unknown'], '1'*32, 65536), (['private-a'], 'bad', 65536), (['private-a'], '1'*32, 0),
    (['private-a','private-b','private-c'], '1'*32, 2048)])
def test_invalid_selection_or_budget(selection, challenge, budget):
    report = source()
    with pytest.raises(ValueError):
        exchange.prepare(report, report[exchange.WORKLIST_PIN], selection, challenge, budget)


@pytest.mark.parametrize('fault', ['wrong_packet', 'unknown_ref', 'duplicate', 'missing', 'invalid_advice', 'invalid_priority',
    'missing_text', 'extra_field', 'no_suggestion_priority', 'wrong_mapping', 'wrong_envelope', 'wrong_custody_pin', 'wrong_response_pin'])
def test_invalid_response_or_custody_refused(fault):
    args = material()
    response = args[5]
    row = response['dispositions'][0]
    if fault == 'wrong_packet': response['packet_bytes_sha256'] = '0'*64
    elif fault == 'unknown_ref': row['reference'] = 't999'
    elif fault == 'duplicate': response['dispositions'][1]['reference'] = row['reference']
    elif fault == 'missing': response['dispositions'].pop()
    elif fault == 'invalid_advice': row['advice'] = 'execute'
    elif fault == 'invalid_priority': row['priority'] = 'approve'
    elif fault == 'missing_text': row['uncertainty'] = ''
    elif fault == 'extra_field': row['execution_authorized'] = True
    elif fault == 'no_suggestion_priority': row['advice'] = 'no_suggestion'
    elif fault == 'wrong_mapping':
        args[3]['mapping'][0]['task_sha256'] = '0'*64
        args[3][exchange.CUSTODY_PIN] = exchange.digest({k:v for k,v in args[3].items() if k != exchange.CUSTODY_PIN})
        args[4] = args[3][exchange.CUSTODY_PIN]
    elif fault == 'wrong_envelope': args[2]['packet']['observations'][0]['unselected_predecessor_count'] = 0
    elif fault == 'wrong_custody_pin': args[4] = '0'*64
    else: args[6] = 'bad'
    with pytest.raises(ValueError): exchange.review(*args)


def test_challenge_changes_packet_and_no_mutation():
    args = material()
    before = deepcopy(args)
    first = exchange.review(*args)
    assert first == exchange.review(*args)
    first['dispositions'][0]['untrusted_advice']['rationale'] = 'changed'
    assert args == before
    envelope, custody = exchange.prepare(args[0], args[1], ['private-b','private-c'], '2'*32)
    assert envelope['packet_bytes_sha256'] != args[2]['packet_bytes_sha256']
