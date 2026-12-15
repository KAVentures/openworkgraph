"""Opt-in contract context keeps omitted details and private mapping separate."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_investigation_worklist_context as context
from evals import task_context_pilot_delivery_advisory_investigation_worklist_exchange as exchange
from evals import task_context_pilot_delivery_advisory_investigation_lineage_plan_author as author
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment_delta as delta
from test_task_context_pilot_delivery_advisory_investigation_worklist_exchange import source
from test_task_context_pilot_delivery_advisory_investigation_plan_amendment_delta import task
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage import plan, sign

SCOPE = 'f'*64


def material():
    worklist = source()
    tasks = []
    for row in worklist['tasks']:
        value = task(row['task_id'], row['depends_on'], title='Selected title')
        value.update(objective='Human authored objective', required_artifacts=[{'artifact_id':'private-artifact',
            'kind':'metric_observation','description':'Selected artifact description'}], criteria=[{
                'criterion_id':'private-criterion','metric':'missing_count','unit':'count','operator':'equal',
                'threshold':0,'artifact_id':'private-artifact'}])
        value['task_sha256'] = context.digest({key:value[key] for key in delta.TASK_KEYS})
        row['task_sha256'] = value['task_sha256']
        row['criteria'] = [{**value['criteria'][0], 'declared_observed_value':None, 'criterion_disposition':None,
                            'measurement_truth_verified':False, 'observation_artifact_bytes_sha256':None}]
        tasks.append(value)
    old, _ = plan(tasks, 1)
    old['template_sha256'] = 'e'*64
    spec = {'format':author.SPEC,'human_review_sha256':old['human_review_sha256'],'template_sha256':old['template_sha256'],
            'tasks':[{key:row[key] for key in delta.TASK_KEYS} for row in tasks]}
    old['specification_sha256'] = context.digest(spec)
    old, pp = sign(old, author.PLAN_PIN)
    worklist['current_plan_sha256'] = pp
    worklist, wp = sign(worklist, exchange.WORKLIST_PIN)
    selection = [context.selection(tasks[1]['task_id'], tasks[1]['task_sha256'], ['title','criteria','declared_numeric_observations']),
                 context.selection(tasks[2]['task_id'], tasks[2]['task_sha256'], [])]
    intent = context.specification(SCOPE, wp, pp, '1'*32, selection)
    return [SCOPE, worklist, wp, old, pp, intent, context.digest(intent)]


def test_explicit_context_selection_and_private_opaque_mapping():
    args = material()
    envelope, custody = context.prepare(*args)
    first, second = envelope['packet']['observations']
    assert first['selected_contract_context']['title'] == 'Selected title'
    assert first['selected_contract_context']['criteria'][0]['declared_observed_value'] is None
    assert first['selected_contract_context']['criteria'][0]['artifact_reference'] == 'a001'
    assert second['selected_contract_context'] == {}
    raw = context.canonical(envelope)
    for secret in ('private-a','private-b','private-c','private-artifact','private-criterion','Human authored objective',
                   'Selected artifact description', args[2], args[4], SCOPE):
        assert secret.encode() not in raw
    assert envelope['packet']['human_authored_text_may_contain_sensitive_data']
    assert not envelope['packet']['external_distribution_authorized']
    assert custody['context_spec'] == args[5]


def test_numeric_values_are_opt_in_and_missingness_is_preserved():
    args = material()
    args[5]['tasks'][0]['fields'].remove('declared_numeric_observations')
    args[-1] = context.digest(args[5])
    value, _ = context.prepare(*args)
    assert 'declared_observed_value' not in value['packet']['observations'][0]['selected_contract_context']['criteria'][0]


@pytest.mark.parametrize('which', ['scope','worklist','plan','task','unknown_task','field','duplicate_field','numeric_without_criteria',
                                   'no_fields','duplicate_task','bad_challenge','bad_budget','bad_pin'])
def test_invalid_or_stale_context_intent_refused(which):
    args = material()
    spec = args[5]
    first = spec['tasks'][0]
    if which == 'scope': spec['scope_sha256'] = '0'*64
    elif which == 'worklist': spec['worklist_sha256'] = '0'*64
    elif which == 'plan': spec['current_plan_sha256'] = '0'*64
    elif which == 'task': first['task_sha256'] = '0'*64
    elif which == 'unknown_task': first['task_id'] = 'missing'
    elif which == 'field': first['fields'].append('owner_label')
    elif which == 'duplicate_field': first['fields'].append('title')
    elif which == 'numeric_without_criteria': first['fields'].remove('criteria')
    elif which == 'no_fields': first['fields'].clear()
    elif which == 'duplicate_task': spec['tasks'].append(deepcopy(first))
    elif which == 'bad_challenge': spec['challenge'] = 'bad'
    elif which == 'bad_budget': spec['max_bytes'] = 1
    args[-1] = '0'*64 if which == 'bad_pin' else context.digest(spec)
    with pytest.raises(ValueError): context.prepare(*args)


def test_response_binds_exact_context_packet_and_not_categorical_packet():
    args = material()
    envelope, custody = context.prepare(*args)
    response = {'format':exchange.RETURN, 'packet_bytes_sha256':envelope['packet_bytes_sha256'],
                'dispositions':[{'reference':ref,'advice':'request_more_context','priority':'first',
                                 'rationale':'Inspect', 'uncertainty':'Incomplete'} for ref in ('t001','t002')]}
    params = (*args[:5], envelope, custody, custody[exchange.CUSTODY_PIN], response, context.digest(response))
    result = context.review(*params)
    assert result['dispositions'][0]['original_task']['task_id'] == 'private-b'
    assert not result['semantic_advice_verified']
    ordinary, _ = exchange.prepare(args[1],args[2],['private-b','private-c'],'1'*32)
    response['packet_bytes_sha256'] = ordinary['packet_bytes_sha256']
    with pytest.raises(ValueError): context.review(*params)


def test_determinism_and_no_mutation():
    args = material(); saved = deepcopy(args)
    first = context.prepare(*args)
    assert first == context.prepare(*args)
    first[0]['packet']['observations'][0]['selected_contract_context'].clear()
    assert args == saved
