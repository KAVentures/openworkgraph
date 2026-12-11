import copy
import pytest
from shared import ai_native_pilot_decision as pilot


@pytest.fixture
def inputs():
    p={'format':'openworkgraph.native-shadow-roster.v1','package_sha256':'a'*64,
       'cases':[{'case_id':'case_1'},{'case_id':'case_2'}],'execution_authorized':False}
    p['plan_sha256']=pilot.digest(p)
    spec={'currency':'SEK','minimum_quality_success_bps':7500,'maximum_wrong_action_bps':0,
          'maximum_cost_per_success_minor':500,'minimum_cases':2,'review_policy_sha256':'b'*64,'scope_label':'Finance pilot'}
    f=pilot.criteria(p,p['package_sha256'],spec)
    j={'format':pilot.JOINT,'idea_id':'idea_1','project_id':'project_1','idea_revision':1,'spec_sha256':'c'*64,
       'plan_sha256':p['plan_sha256'],'package_sha256':p['package_sha256'],'case_count':2,
       'exact_declared_case_ids_match':True,'response_run_limit_reached':False,'unassigned_returned_execution_count':0,
       **{k:False for k in ('business_outcomes_verified','case_association_verified','package_to_project_association_verified','source_read_performed','execution_authorized')},
       'cases':[{'case_id':i,'native_observation_status':'no_deviation_in_returned_events',
                 'historical_source_status':'historical_operation_reported_verified','historical_source_document_sha256':'d'*64,
                 'source_reference_needs_review':False} for i in f['case_ids']]}
    j['review_sha256']=pilot.digest(j)
    reviews=[{'case_id':i,'arm':a,'status':'reviewed','output_sha256':'e'*64,'review_policy_sha256':'b'*64,
              'reviewer_id':'reviewer','task_success':True,'consequential_wrong_action':False,'human_minutes':5}
             for i in f['case_ids'] for a in pilot.ARMS]
    costs=[{'case_id':i,'arm':a,'currency':'SEK','components':{k:{'minor_units':100 if a=='human_baseline' else 50,
               'basis':'estimated','source_sha256':None} for k in pilot.COSTS}} for i in f['case_ids'] for a in pilot.ARMS]
    fixed={a:{'currency':'SEK','minor_units':200,'basis':'estimated','source_sha256':None} for a in pilot.ARMS}
    return [f,f['criteria_sha256'],p,j,'idea_1','project_1',reviews,costs,fixed]


def repin(doc,k):
    doc[k]=pilot.digest({a:b for a,b in doc.items() if a!=k})


def test_complete_cost_and_quality(inputs):
    result=pilot.compare(*inputs)
    assert result['decision']=='declared_criteria_met_review_required'
    assert result['arms']['human_baseline']['reported_total_cost_minor']==1000
    assert result['arms']['ai_pilot']['reported_total_cost_minor']==600
    assert result['arms']['ai_pilot']['cost_per_qualified_success_minor']=={'numerator':600,'denominator':2}
    assert result['reported_cost_per_success_delta_minor']=={'numerator':-200,'denominator':1}
    assert not result['business_outcomes_verified'] and not result['execution_authorized']
    assert result['report_sha256']==pilot.digest({k:v for k,v in result.items() if k!='report_sha256'})


def test_missing_cost_is_not_zero(inputs):
    inputs[7][1]['components']['model']=None
    r=pilot.compare(*inputs);a=r['arms']['ai_pilot']
    assert a['known_cost_subtotal_minor']==550 and a['unknown_cost_components']==1
    assert a['reported_total_cost_minor'] is None and a['cost_per_qualified_success_minor'] is None
    assert r['gates']['cost_per_qualified_success']=='unresolved'
    assert r['reported_cost_per_success_delta_minor'] is None


def test_missing_review_and_unknown_wrong_action_bounds(inputs):
    inputs[6].pop(1)
    r=pilot.compare(*inputs);a=r['arms']['ai_pilot']
    assert a['planned_cases']==2 and a['qualified_success_lower']=={'numerator':1,'denominator':2}
    assert a['qualified_success_upper']=={'numerator':2,'denominator':2}
    assert r['gates']['quality_success']=='unresolved' and r['gates']['wrong_action']=='unresolved'
    assert a['cost_per_qualified_success_minor'] is None


def test_wrong_action_overrides_success(inputs):
    inputs[6][1]['consequential_wrong_action']=True
    r=pilot.compare(*inputs)
    assert r['gates']['wrong_action']=='not_met' and r['gates']['quality_success']=='not_met'
    assert r['decision']=='criteria_not_met'


def test_failed_attempt_retained(inputs):
    inputs[6][1]={'case_id':'case_1','arm':'ai_pilot','status':'failed'}
    r=pilot.compare(*inputs);a=r['arms']['ai_pilot']
    assert a['qualified_success_upper']=={'numerator':1,'denominator':2}
    assert a['wrong_action_unknown_count']==1 and a['reported_human_minutes'] is None
    assert a['cost_per_qualified_success_minor']=={'numerator':600,'denominator':1}


def test_zero_success_no_division(inputs):
    for r in inputs[6]:r['task_success']=False
    a=pilot.compare(*inputs)['arms']['ai_pilot'];assert a['cost_per_qualified_success_minor'] is None


@pytest.mark.parametrize('change',['trace_limit','unassigned','native','source','stale'])
def test_evidence_gaps_remain_separate(inputs,change):
    j=inputs[3];row=j['cases'][0]
    if change=='trace_limit':j['response_run_limit_reached']=True
    elif change=='unassigned':j['unassigned_returned_execution_count']=1
    elif change=='native':row['native_observation_status']='not_assigned'
    elif change=='source':row.update(historical_source_status='missing_document',historical_source_document_sha256=None,source_reference_needs_review=None)
    elif change=='stale':row['source_reference_needs_review']=True
    repin(j,'review_sha256')
    r=pilot.compare(*inputs);assert r['gates']['native_and_source_coverage']=='unresolved'
    assert r['decision']=='additional_evidence_required'
    assert r['gates']['quality_success']=='met'


@pytest.mark.parametrize('change',['pin','criteria','joint','joint_claim','idea','package','case','duplicate','currency','negative','bool','billed','zero','review_policy','unknown_arm','fixed_currency'])
def test_refuses_bad_lineage_or_accounting(inputs,change):
    f,_,p,j,_,_,reviews,costs,fixed=inputs
    if change=='pin':inputs[1]='0'*64
    elif change=='criteria':f['criteria']['maximum_cost_per_success_minor']=999
    elif change=='joint':j['case_count']=1
    elif change=='joint_claim':j['execution_authorized']=True;repin(j,'review_sha256')
    elif change=='idea':inputs[4]='other'
    elif change=='package':p['package_sha256']='0'*64
    elif change=='case':j['cases'][0]['case_id']='case_other';repin(j,'review_sha256')
    elif change=='duplicate':reviews[1]=copy.deepcopy(reviews[0])
    elif change=='currency':costs[0]['currency']='USD'
    elif change=='negative':costs[0]['components']['model']['minor_units']=-1
    elif change=='bool':costs[0]['components']['model']['minor_units']=True
    elif change=='billed':costs[0]['components']['model']['basis']='billed'
    elif change=='zero':costs[0]['components']['model']['basis']='declared_zero'
    elif change=='review_policy':reviews[0]['review_policy_sha256']='0'*64
    elif change=='unknown_arm':reviews[0]['arm']='other'
    elif change=='fixed_currency':fixed['ai_pilot']['currency']='USD'
    with pytest.raises(ValueError):pilot.compare(*inputs)
