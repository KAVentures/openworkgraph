import copy
from fractions import Fraction
import pytest
from shared import ai_native_usage as usage
from shared import ai_native_pilot_decision as pilot
from test_ai_native_pilot_decision import inputs


@pytest.fixture
def data(inputs):
    frozen, pin, plan = inputs[:3]
    ledger=usage.template(frozen,pin,plan)
    ledger['inventory_complete_declared']=True
    for row in ledger['coverage']:
        row['expected_request_count']=2 if row['case_id']=='case_1' and row['arm']=='ai_pilot' else 0
    rates={'uncached_input':'1000000','cache_read_input':'200000','cache_write_5m':'1250000',
           'cache_write_1h':'2000000','cache_write_unspecified':None,'output':'2000000'}
    ledger['rates']=[{'provider':'openai','model':'example','currency':'SEK',
                      'minor_units_per_million':rates,'source_sha256':'f'*64}]
    base={'provider':'openai','model':'example','case_id':'case_1','arm':'ai_pilot',
          'status':'completed','usage_format':'openai_chat','source_sha256':'e'*64,'billed':None,
          'usage':{'prompt_tokens':100,'completion_tokens':20,'total_tokens':120,
                   'prompt_tokens_details':{'cached_tokens':50},'completion_tokens_details':{'reasoning_tokens':10}}}
    ledger['receipts']=[{**copy.deepcopy(base),'receipt_id':'one','request_id':'request_one'},
                        {**copy.deepcopy(base),'receipt_id':'two','request_id':'request_two','status':'failed',
                         'billed':{'currency':'SEK','minor_units':10,'source_sha256':'d'*64}}]
    return frozen,pin,plan,ledger


def run(data):return usage.reconcile(*data)


def test_cache_and_reasoning_subset_billed_precedence_and_retry(data):
    result=run(data);rows=result['receipts'];first=rows[0];second=rows[1]
    assert first['token_buckets']['uncached_input']==50
    assert first['token_buckets']['cache_read_input']==50
    assert first['reasoning_output_subset']==10
    assert first['chosen_cost_minor']=={'numerator':100,'denominator':1}
    assert second['estimated_cost_minor']==first['estimated_cost_minor']
    assert second['chosen_cost_minor']=={'numerator':10,'denominator':1}
    assert result['overall']['statuses']=={'completed':1,'failed':1}
    assert result['overall']['tokens']['output']['complete_total']==40
    assert result['overall']['tokens']['uncached_input']['complete_total']==100
    assert result['by_model'][0]['receipt_count']==2
    costs=usage.model_components(result,result['report_sha256'])
    assert len(costs)==4
    ai=next(r for r in costs if r['case_id']=='case_1' and r['arm']=='ai_pilot')
    assert ai['model']=={'minor_units':110,'basis':'estimated','source_sha256':result['report_sha256']}
    assert not result['billing_verified'] and not result['token_savings_verified']


def test_openai_responses():
    counts,reasoning,extra,notes=usage.normalize('openai_responses',{'input_tokens':100,'output_tokens':50,
       'total_tokens':150,'input_tokens_details':{'cached_tokens':20},'output_tokens_details':{'reasoning_tokens':30}})
    assert counts['uncached_input']==80 and counts['output']==50 and reasoning==30 and not extra


def test_openai_missing_cache_never_assumed_zero():
    counts,_,_,notes=usage.normalize('openai_chat',{'prompt_tokens':100,'completion_tokens':50})
    assert counts['uncached_input'] is None and counts['cache_read_input'] is None
    assert 'cached_input_detail_missing' in notes


def test_audio_not_estimated():
    counts,_,extra,_=usage.normalize('openai_chat',{'prompt_tokens':100,'completion_tokens':50,
       'prompt_tokens_details':{'cached_tokens':0,'audio_tokens':10}})
    assert extra
    assert usage.estimate(counts,dict.fromkeys(usage.BUCKETS,Fraction(1)),extra) is None


def test_anthropic_exclusive_cache_buckets():
    counts,reasoning,extra,_=usage.normalize('anthropic_messages',{'input_tokens':100,'output_tokens':50,
        'cache_read_input_tokens':200,'cache_creation_input_tokens':70,'cache_creation':{
            'ephemeral_5m_input_tokens':20,'ephemeral_1h_input_tokens':50}})
    assert counts=={'uncached_input':100,'cache_read_input':200,'cache_write_5m':20,
                    'cache_write_1h':50,'cache_write_unspecified':0,'output':50}
    assert reasoning is None and not extra


def test_anthropic_unknown_duration_and_tool_cost():
    counts,_,extra,_=usage.normalize('anthropic_messages',{'input_tokens':100,'output_tokens':50,
         'cache_read_input_tokens':0,'cache_creation_input_tokens':70,'server_tool_use':{'web_search_requests':1}})
    assert counts['cache_write_unspecified']==70 and extra
    assert usage.estimate(counts,dict.fromkeys(usage.BUCKETS,Fraction(1)),extra) is None


def test_normalized_local_compute_unknown():
    raw={**dict.fromkeys(usage.BUCKETS,0),'reasoning_output':None,'other_billable_usage_unknown':True}
    counts,_,extra,_=usage.normalize('normalized',raw)
    assert extra and usage.estimate(counts,dict.fromkeys(usage.BUCKETS,Fraction(1)),extra) is None


@pytest.mark.parametrize('bad',[{'prompt_tokens':1,'completion_tokens':1,'total_tokens':3},
    {'prompt_tokens':1,'completion_tokens':1,'prompt_tokens_details':{'cached_tokens':2}},
    {'prompt_tokens':1,'completion_tokens':1,'completion_tokens_details':{'reasoning_tokens':2}},
    {'prompt_tokens':True,'completion_tokens':1}, {'prompt_tokens':1,'completion_tokens':-1},
    {'prompt_tokens':1,'completion_tokens':1,'content':'private data'}])
def test_invalid_openai_usage(bad):
    with pytest.raises(ValueError):usage.normalize('openai_chat',bad)


@pytest.mark.parametrize('change',['unallocated','missing_count','wrong_count','incomplete','unpriced','missing_cache'])
def test_blocked_cost_candidates(data,change):
    ledger=data[3]
    if change=='unallocated':ledger['receipts'][0].update(case_id=None,arm=None)
    elif change=='missing_count':ledger['coverage'][1]['expected_request_count']=None
    elif change=='wrong_count':ledger['coverage'][1]['expected_request_count']=3
    elif change=='incomplete':ledger['inventory_complete_declared']=False
    elif change=='unpriced':ledger['rates'][0]['minor_units_per_million']['output']=None
    elif change=='missing_cache':ledger['receipts'][0]['usage'].pop('prompt_tokens_details')
    result=run(data);r=next(r for r in result['cases'] if r['case_id']=='case_1' and r['arm']=='ai_pilot')
    assert r['cost_candidate'] is None and r['blockers']
    if change=='unallocated':assert result['unallocated']['receipt_count']==1 and usage.model_components(result,result['report_sha256'])==[]


def test_round_once_after_aggregation(data):
    ledger=data[3];ledger['receipts'][1]['billed']=None
    for k in usage.BUCKETS:ledger['rates'][0]['minor_units_per_million'][k]='1000'
    r=run(data);ai=next(x for x in r['cases'] if x['case_id']=='case_1' and x['arm']=='ai_pilot')
    assert ai['summary']['complete_declared_receipt_cost_minor']=={'numerator':6,'denominator':25}
    assert ai['cost_candidate']['minor_units']==1


@pytest.mark.parametrize('change',['duplicate_request','duplicate_id','wrong_currency','duplicate_rate','unknown_case','unknown_arm','negative_rate','float_rate','missing_coverage','bad_bill','bad_pin'])
def test_invalid_ledger(data,change):
    ledger=data[3]
    if change=='duplicate_request':ledger['receipts'][1]['request_id']=ledger['receipts'][0]['request_id']
    elif change=='duplicate_id':ledger['receipts'][1]['receipt_id']=ledger['receipts'][0]['receipt_id']
    elif change=='wrong_currency':ledger['currency']='USD'
    elif change=='duplicate_rate':ledger['rates'].append(copy.deepcopy(ledger['rates'][0]))
    elif change=='unknown_case':ledger['receipts'][0]['case_id']='case_other'
    elif change=='unknown_arm':ledger['receipts'][0]['arm']='other'
    elif change=='negative_rate':ledger['rates'][0]['minor_units_per_million']['output']='-1'
    elif change=='float_rate':ledger['rates'][0]['minor_units_per_million']['output']=1.5
    elif change=='missing_coverage':ledger['coverage'].pop()
    elif change=='bad_bill':ledger['receipts'][1]['billed']['source_sha256']='bad'
    elif change=='bad_pin':ledger['criteria_sha256']='0'*64
    with pytest.raises(ValueError):run(data)


def test_component_report_tampering_refused(data):
    result=run(data);pin=result['report_sha256'];result['cases'][0]['cost_candidate']['minor_units']=99
    with pytest.raises(ValueError):usage.model_components(result,pin)
