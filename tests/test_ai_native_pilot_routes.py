"""Route regression: exact original input recomputation and no provider calls."""
import copy
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import ai_native_pilot_routes as routes
from server import joint_shadow_source_routes as joint_routes
from shared import ai_native_pilot_decision as pilot
from shared import native_shadow_roster as native
from shared import ai_native_usage as usage
from test_ai_native_pilot_decision import inputs


@pytest.fixture
def local(inputs, monkeypatch):
    manifest = {
        'format': native.PACKAGE,
        'mode': 'shadow_only',
        'packet_sha256': '1' * 64,
        'proposal_sha256': '2' * 64,
        'draft_sha256': '3' * 64,
        'execution_authorized': False,
        'deployment_verified': False,
        'client_permissions_verified': False,
        'semantic_correctness_verified': False,
    }
    manifest['package_sha256'] = native.digest(manifest)
    roster = native.freeze(manifest, manifest['package_sha256'], [
        {'case_id': cid, 'expected_framework': 'fixture', 'reviewed_tool_labels': []}
        for cid in ('case_1','case_2')
    ], confirmed=True)
    spec = inputs[0]['criteria']
    frozen = pilot.criteria(roster, roster['package_sha256'], spec)
    observed = copy.deepcopy(inputs[3])
    observed.update(plan_sha256=roster['plan_sha256'], package_sha256=roster['package_sha256'])
    observed['review_sha256'] = pilot.digest({k:v for k,v in observed.items() if k != 'review_sha256'})
    calls=[]
    def recompute(idea,project,payload,**kwargs):
        calls.append((idea,project,payload))
        assert payload['plan'] == roster and payload['plan_sha256'] == roster['plan_sha256']
        assert payload['trace'] == {'original':True} and payload['assignments'] == []
        return copy.deepcopy(observed)
    monkeypatch.setattr(joint_routes, 'dashboard_session_valid', lambda v:v=='owner')
    monkeypatch.setattr(routes.joint,'review',recompute)
    app=FastAPI()
    app.include_router(routes.router)
    return TestClient(app),roster,frozen,observed,calls,inputs


def test_freeze_and_recompute_original_joint_input(local):
    client,roster,frozen,observed,calls,inputs=local
    headers={'Authorization':'OWG-Session owner'}
    criteria_req={'plan_json':json.dumps(roster),'plan_sha256':roster['plan_sha256'],
                  'criteria':frozen['criteria'],'confirm_freeze':True}
    assert client.post('/v1/ai-native-pilot/criteria',json=criteria_req).status_code==403
    result=client.post('/v1/ai-native-pilot/criteria',json=criteria_req,headers=headers)
    assert result.status_code==200,result.text
    assert result.json()==frozen and result.headers['cache-control']=='no-store'
    assert not calls
    endpoint='/v1/automation-pipeline/idea_1/projects/project_1/pilot-decision'
    payload={'joint_input':{'plan_json':json.dumps(roster),'plan_sha256':roster['plan_sha256'],
        'trace_json':json.dumps({'original':True}),'trace_sha256':'5'*64,
        'assignments_json':'[]','source_cohort':{}},
        'expected_joint_review_sha256':observed['review_sha256'],
        'criteria_json':json.dumps(frozen),'criteria_sha256':frozen['criteria_sha256'],
        'declarations_json':json.dumps({'reviews':inputs[6],'costs':inputs[7],'fixed':inputs[8]})}
    result=client.post(endpoint,json=payload,headers=headers)
    assert result.status_code==200,result.text
    assert result.json()['decision']=='declared_criteria_met_review_required'
    assert len(calls)==1 and not result.json()['execution_authorized']
    assert client.post(endpoint,json={**payload,'expected_joint_review_sha256':'0'*64},headers=headers).status_code==422
    assert client.post(endpoint,json={**payload,'joint_input':observed},headers=headers).status_code==422


def test_usage_route_preserves_exact_report_and_unknowns(local):
    client,roster,frozen,_,calls,_=local
    headers={'Authorization':'OWG-Session owner'}
    ledger=usage.template(frozen,frozen['criteria_sha256'],roster)
    payload={'plan_json':json.dumps(roster),'plan_sha256':roster['plan_sha256'],
             'criteria_json':json.dumps(frozen),'criteria_sha256':frozen['criteria_sha256'],
             'ledger_json':json.dumps(ledger)}
    url='/v1/ai-native-pilot/usage-reconcile'
    assert client.post(url,json=payload).status_code==403
    result=client.post(url,json=payload,headers=headers)
    assert result.status_code==200,result.text
    value=result.json();raw=json.loads(value['report_json'])
    assert value['components']==[] and value['unknown_cost_count']==0
    assert raw['report_sha256']==value['report_sha256']
    assert all(r['blockers'] for r in raw['cases']) and not calls
    assert not value['billing_verified'] and not value['execution_authorized']
    assert client.post(url,json={**payload,'criteria_sha256':'0'*64},headers=headers).status_code==422
    assert client.post(url,content='{}',headers=headers).status_code==415
    for script in ('/ai-native-pilot-decision.js','/ai-native-pilot-usage.js'):
        assert client.get(script).status_code==200
