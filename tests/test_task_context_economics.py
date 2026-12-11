import copy
import pytest
from evals import task_context_ablation as ab
from evals import task_context_economics as econ
from shared import ai_native_pilot_decision as pilot
from shared import ai_native_usage as usage


@pytest.fixture
def dataset():
    settings={'model_id':'fixture','settings_sha256':'a'*64}
    cases=[{'case_id':fold,'fold':fold,'source_state_sha256':'b'*64,'task_sha256':'c'*64,
            'request_sha256_by_arm':dict(zip(ab.ARMS,['d'*64,'e'*64,'f'*64]))} for fold in econ.FOLDS]
    plan=ab.plan(cases,settings); pin=plan['plan_sha256']; rows=[]; snapshots=[]
    for slot in plan['slots']:
        sid=slot['slot_id']; arm=slot['arm']; i=ab.ARMS.index(arm)
        rows.append({**{k:slot[k] for k in ('slot_id','request_sha256','source_state_sha256')},**settings,
                     'status':'completed','output_sha256':'0'*64,'review':{'reviewer_id':'r','output_sha256':'0'*64,
                     'task_success':True,'consequential_wrong_action':False,'wrong_assumptions':0}})
        snapshots.append({'slot_id':sid,'request_sha256':slot['request_sha256'],'request_bytes':100+i*50,
                          'response_sha256':'1'*64,'response_bytes':300,'response_model':'fixture',
                          'response_usage':{'prompt_tokens':100+i*10,'completion_tokens':20,
                                            'prompt_tokens_details':{'cached_tokens':10}},'elapsed_ms':1000+i*100})
    collected={'format':'openworkgraph.task-context-collected-evaluation.v1','report':ab.score(plan,pin,rows),
               'interrupted_slot_ids':[],'attempts':rows,'transport_attested':False}
    spec=econ.template(plan,pin,'local','SEK')
    spec['rates']=[{'provider':'local','model':'fixture','currency':'SEK','source_sha256':'2'*64,
                    'minor_units_per_million':dict.fromkeys(usage.BUCKETS,'1000000')}]
    zero={'minor_units':0,'basis':'declared_zero','source_sha256':None}
    for r in spec['slot_costs']:r['extras']=dict.fromkeys(econ.EXTRAS,zero)
    for f in econ.FOLDS:spec['fixed_by_fold_arm'][f]=dict.fromkeys(econ.ARMS,zero)
    return [plan,pin,collected,snapshots,spec,pilot.digest(spec)]


def run(d):return econ.analyze(*d)


def repin(d):d[5]=pilot.digest(d[4])


def rescore(d):d[2]['report']=ab.score(d[0],d[1],d[2]['attempts'])


def test_exact_cost_and_matched_tokens(dataset):
    r=run(dataset);h=r['by_fold']['holdout'];control=h['arms']['control']
    assert control['cost_per_qualified_success_minor']=={'numerator':120,'denominator':1}
    c=h['matched_contrasts']['augmented_vs_control']
    assert c['input_tokens']['mean_right_minus_left']=={'numerator':20,'denominator':1}
    assert c['request_bytes']['mean_right_minus_left']=={'numerator':100,'denominator':1}
    assert c['full_population_cost_per_qualified_success_delta_minor']=={'numerator':20,'denominator':1}
    assert not r['superiority_claimed'] and not r['billing_verified']


def test_missing_slot_remains_in_denominator(dataset):
    r=dataset[2]['attempts'].pop();dataset[3].pop();dataset[2]['interrupted_slot_ids']=[r['slot_id']];rescore(dataset)
    arm=next(s['arm'] for s in dataset[0]['slots'] if s['slot_id']==r['slot_id'])
    h=run(dataset)['by_fold']['holdout']['arms'][arm]
    assert h['planned_slots']==2 and h['dispositions']['interrupted']==1
    assert h['qualified_success_lower']=={'numerator':1,'denominator':2}
    assert h['cost_per_qualified_success_minor'] is None


def test_unknown_cache_blocks_cost_not_bytes(dataset):
    dataset[3][0]['response_usage'].pop('prompt_tokens_details')
    r=run(dataset);row=r['slots'][0]
    assert row['request_bytes']==100 and row['chosen_model_cost_minor'] is None
    assert row['token_buckets']['uncached_input'] is None


def test_billed_override_not_double_counted(dataset):
    dataset[4]['slot_costs'][0]['model']={'minor_units':10,'basis':'billed','source_sha256':'a'*64};repin(dataset)
    row=run(dataset)['slots'][0]
    assert row['chosen_model_cost_minor']=={'numerator':10,'denominator':1}
    assert row['estimated_model_cost_minor']=={'numerator':120,'denominator':1}


def test_failure_not_qualified_and_wrong_action_unknown(dataset):
    row=dataset[2]['attempts'][0];row.update(status='failed',output_sha256=None,review=None);rescore(dataset)
    row=run(dataset)['slots'][0]
    assert row['qualified_success'] is False and row['consequential_wrong_action'] is None


@pytest.mark.parametrize('bad',['plan','spec','report','duplicate','response','model','foreign','missing_cost'])
def test_reject_inconsistent_inputs(dataset,bad):
    if bad=='plan':dataset[1]='0'*64
    elif bad=='spec':dataset[5]='0'*64
    elif bad=='report':dataset[2]['report']['planned_attempts']=0
    elif bad=='duplicate':dataset[3][1]=copy.deepcopy(dataset[3][0])
    elif bad=='response':dataset[3][0]['response_bytes']=None
    elif bad=='model':dataset[3][0]['response_model']='other'
    elif bad=='foreign':dataset[4]['rates'][0]['model']='other';repin(dataset)
    else:dataset[4]['slot_costs'][0]['extras'].pop('tool');repin(dataset)
    with pytest.raises(ValueError):run(dataset)
