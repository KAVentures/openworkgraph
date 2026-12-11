"""Reconcile operator-supplied request metadata and declared price snapshots.

No provider connection, inference, invoice verification, or credentials. The
operator supplies usage-only metadata; original response content is not needed.
All cost results are reported or estimated, never independently verified bills.
"""
from collections import Counter, defaultdict
from fractions import Fraction
import argparse
import json
import os
from pathlib import Path
import re

from . import ai_native_pilot_decision as pilot

FORMAT = 'openworkgraph.ai-native-usage-reconciliation.v1'
LEDGER = 'openworkgraph.ai-native-usage-ledger.v1'
MAX_RECEIPTS = 10000
MAX_BYTES = 16 * 1024 * 1024
MAX_TOKENS = 10**12
MAX_RATE = 10**15
BUCKETS = ('uncached_input','cache_read_input','cache_write_5m','cache_write_1h',
           'cache_write_unspecified','output')
FORMATS = ('openai_chat','openai_responses','anthropic_messages','normalized')
STATES = ('completed','failed','timeout','cancelled','unknown')
ARMS = pilot.ARMS
TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,199}\Z')
DECIMAL = re.compile(r'(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,6})?\Z')
require = pilot.require
exact = pilot.exact
pin = pilot.pin
integer = pilot.integer


def name(value):
    return isinstance(value,str) and TOKEN.fullmatch(value) is not None


def count(value):
    require(integer(value,0,MAX_TOKENS),'Invalid token count')
    return value


def optional_count(value):
    return None if value is None else count(value)


def fraction(value):
    if value is None:
        return None
    require(isinstance(value,str) and DECIMAL.fullmatch(value),'Invalid declared rate decimal')
    result=Fraction(value)
    require(result<=MAX_RATE,'Rate exceeds bound')
    return result


def rational(value):
    return None if value is None else {'numerator':value.numerator,'denominator':value.denominator}


def ceil(value):
    return -(-value.numerator//value.denominator)


def keys(value, required, optional=()):
    require(isinstance(value,dict) and set(required)<=set(value)<=set(required)|set(optional),
            'Unexpected usage metadata fields; provide usage-only metadata')


def details(value, allowed):
    if value is None:
        return {}
    keys(value,(),allowed)
    return {k:optional_count(v) for k,v in value.items()}


def total_consistent(total, parts):
    if total is not None and all(x is not None for x in parts):
        require(total==sum(parts),'Inconsistent reported total token count')


def normalized(usage):
    """Explicit six mutually exclusive buckets, with null for missing counts."""
    exact(usage,(*BUCKETS,'reasoning_output','other_billable_usage_unknown'), 'normalized usage')
    buckets={k:optional_count(usage[k]) for k in BUCKETS}
    reasoning=optional_count(usage['reasoning_output'])
    if reasoning is not None and buckets['output'] is not None:
        require(reasoning<=buckets['output'],'Reasoning tokens must be within output')
    require(type(usage['other_billable_usage_unknown']) is bool,'Invalid other-usage flag')
    return buckets,reasoning,usage['other_billable_usage_unknown'],[]


def openai_usage(usage,fmt):
    """Cached input and reasoning are subsets, not additive token buckets."""
    if fmt=='openai_chat':
        ik,ok,di,do='prompt_tokens','completion_tokens','prompt_tokens_details','completion_tokens_details'
    else:
        ik,ok,di,do='input_tokens','output_tokens','input_tokens_details','output_tokens_details'
    keys(usage,(ik,ok),(di,do,'total_tokens'))
    total_in,output=count(usage[ik]),count(usage[ok])
    inp=details(usage.get(di),('cached_tokens','audio_tokens'))
    out=details(usage.get(do),('reasoning_tokens','audio_tokens','accepted_prediction_tokens','rejected_prediction_tokens'))
    cached=inp.get('cached_tokens');reasoning=out.get('reasoning_tokens')
    if cached is not None:require(cached<=total_in,'Cached tokens exceed input')
    for key in ('reasoning_tokens','audio_tokens','accepted_prediction_tokens','rejected_prediction_tokens'):
        if out.get(key) is not None:require(out[key]<=output,'Output detail exceeds output total')
    if inp.get('audio_tokens') is not None:require(inp['audio_tokens']<=total_in,'Audio tokens exceed input')
    total_consistent(optional_count(usage.get('total_tokens')),[total_in,output])
    # These formats do not expose separately priced cache writes. No hidden
    # cache-write charge is inferred. Non-text modalities are left unpriced.
    extra=any(d.get('audio_tokens') not in (None,0) for d in (inp,out))
    notes=['cache_write_not_separately_reported']
    if cached is None:notes.append('cached_input_detail_missing')
    if extra:notes.append('non_text_usage_requires_separate_accounting')
    return {'uncached_input':None if cached is None else total_in-cached,
            'cache_read_input':cached,'cache_write_5m':0,'cache_write_1h':0,
            'cache_write_unspecified':0,'output':output},reasoning,extra,notes


def anthropic_usage(usage):
    """Anthropic input excludes reported cache creation and cache reads."""
    keys(usage,('input_tokens','output_tokens'),('cache_creation_input_tokens','cache_read_input_tokens','cache_creation',
        'server_tool_use','service_tier','inference_geo'))
    uncached,output=count(usage['input_tokens']),count(usage['output_tokens'])
    read=optional_count(usage.get('cache_read_input_tokens'))
    writes=optional_count(usage.get('cache_creation_input_tokens'))
    raw=usage.get('cache_creation');five=one=unspecified=None
    notes=[]
    if raw is not None:
        keys(raw,(),('ephemeral_5m_input_tokens','ephemeral_1h_input_tokens'))
        five=optional_count(raw.get('ephemeral_5m_input_tokens'))
        one=optional_count(raw.get('ephemeral_1h_input_tokens'))
        if writes is not None and five is not None and one is not None:
            require(five+one==writes,'Cache creation breakdown differs from total')
            unspecified=0
        elif writes is not None:
            known=sum(x for x in (five,one) if x is not None)
            require(known<=writes,'Cache creation detail exceeds total')
            notes.append('cache_creation_breakdown_incomplete')
    elif writes is not None:
        five=one=0;unspecified=writes
        if writes:notes.append('cache_creation_duration_unspecified')
    if writes==0:
        require(five in (0,None) and one in (0,None),'Nonzero cache detail with zero total')
        five=one=unspecified=0
    if read is None or writes is None:notes.append('cache_usage_detail_missing')
    if usage.get('service_tier') is not None:
        require(isinstance(usage['service_tier'],str) and len(usage['service_tier'])<=80,'Invalid service tier')
        notes.append('service_tier_declared_not_price_matched')
    if usage.get('inference_geo') is not None:
        require(isinstance(usage['inference_geo'],str) and len(usage['inference_geo'])<=80,'Invalid inference geography')
        notes.append('inference_geography_declared_not_price_matched')
    tools=usage.get('server_tool_use')
    extra=False
    if tools is not None:
        require(isinstance(tools,dict) and len(tools)<=20 and all(name(k) for k in tools),'Invalid server tool usage')
        extra=any(count(v)>0 for v in tools.values())
    # Rate snapshots here are model-level; unusual tier/geo is deliberately
    # not priced without explicit normalized metadata or a billed amount.
    extra=extra or usage.get('service_tier') not in (None,'standard') or usage.get('inference_geo') is not None
    if extra:notes.append('additional_or_nonstandard_usage_requires_separate_accounting')
    return {'uncached_input':uncached,'cache_read_input':read,'cache_write_5m':five,
            'cache_write_1h':one,'cache_write_unspecified':unspecified,'output':output},None,extra,notes


def normalize(fmt,usage):
    require(fmt in FORMATS,'Unsupported usage metadata format')
    if usage is None:
        return {k:None for k in BUCKETS},None,True,['usage_not_reported']
    if fmt=='normalized':return normalized(usage)
    if fmt in ('openai_chat','openai_responses'):return openai_usage(usage,fmt)
    return anthropic_usage(usage)


def price_table(rates,currency):
    require(isinstance(rates,list) and len(rates)<=200,'Invalid rate snapshot')
    table={}
    for row in rates:
        exact(row,('provider','model','currency','minor_units_per_million','source_sha256'),'rate row')
        key=(row['provider'],row['model'])
        require(all(name(x) for x in key) and key not in table and row['currency']==currency
                and pin(row['source_sha256']),'Invalid or duplicate rate snapshot entry')
        exact(row['minor_units_per_million'],BUCKETS,'token price buckets')
        table[key]={k:fraction(v) for k,v in row['minor_units_per_million'].items()}
    return table


def billed(value,currency):
    if value is None:return None
    exact(value,('currency','minor_units','source_sha256'),'billed amount')
    require(value['currency']==currency and integer(value['minor_units'],0,pilot.MAX_COST)
            and pin(value['source_sha256']),'Invalid billed cost declaration')
    return Fraction(value['minor_units'])


def estimate(buckets,rates,extra):
    if rates is None or extra or any(x is None for x in buckets.values()):return None
    if any(n and rates[k] is None for k,n in buckets.items()):return None
    result=sum((n*rates[k]/1000000 for k,n in buckets.items() if n),Fraction(0))
    require(result<=pilot.MAX_COST,'Estimated request cost exceeds bound')
    return result


def receipt(row,currency,table,ids):
    exact(row,('receipt_id','provider','model','request_id','case_id','arm','status',
               'usage_format','usage','billed','source_sha256'),'request receipt')
    require(all(name(row[k]) for k in ('receipt_id','provider','model','request_id')) and row['status'] in STATES
            and (row['source_sha256'] is None or pin(row['source_sha256'])),'Invalid receipt identity')
    cid,arm=row['case_id'],row['arm']
    require((cid is None and arm is None) or (cid in ids and arm in ARMS),'Invalid request allocation')
    buckets,reasoning,extra,notes=normalize(row['usage_format'],row['usage'])
    charge=billed(row['billed'],currency)
    rate_estimate=estimate(buckets,table.get((row['provider'],row['model'])),extra)
    chosen=charge if charge is not None else rate_estimate
    basis='billed' if charge is not None else 'estimated' if rate_estimate is not None else 'unknown'
    # Token metadata may be unavailable even if a billed amount was declared.
    return {k:row[k] for k in ('receipt_id','provider','model','request_id','case_id','arm','status','usage_format','source_sha256')} | {
        'token_buckets':buckets,'reasoning_output_subset':reasoning,'other_billable_usage_unknown':extra,
        'notes':notes,'billed_cost_minor':rational(charge),'estimated_cost_minor':rational(rate_estimate),
        'chosen_cost_minor':rational(chosen),'cost_basis':basis}


def as_fraction(value):
    return None if value is None else Fraction(value['numerator'],value['denominator'])


def summarize(rows):
    values=[as_fraction(r['chosen_cost_minor']) for r in rows]
    subtotal=sum((v for v in values if v is not None),Fraction(0))
    tokens={}
    for key in BUCKETS:
        counts=[r['token_buckets'][key] for r in rows]
        known=sum(n for n in counts if n is not None)
        missing=sum(n is None for n in counts)
        tokens[key]={'known_subtotal':known,'unknown_receipts':missing,'complete_total':None if missing else known}
    return {'receipt_count':len(rows),'statuses':dict(Counter(r['status'] for r in rows)),
            'cost_basis_counts':dict(Counter(r['cost_basis'] for r in rows)),
            'known_cost_subtotal_minor':rational(subtotal),'unknown_cost_receipts':sum(v is None for v in values),
            'complete_declared_receipt_cost_minor':rational(subtotal) if all(v is not None for v in values) else None,
            'tokens':tokens}


def coverage_index(coverage,ids):
    require(isinstance(coverage,list) and len(coverage)==len(ids)*len(ARMS),'Cover every frozen case and arm')
    result={}
    for row in coverage:
        exact(row,('case_id','arm','expected_request_count'),'case usage coverage')
        key=(row['case_id'],row['arm']);n=row['expected_request_count']
        require(key[0] in ids and key[1] in ARMS and key not in result and
                (n is None or integer(n,0,MAX_RECEIPTS)),'Invalid case usage coverage')
        result[key]=n
    return result


def reconcile(frozen,criteria_pin,plan,ledger):
    """Return exact per-case cost candidates; never write to pilot records."""
    pilot.validate_criteria(frozen,criteria_pin,plan)
    exact(ledger,('format','criteria_sha256','currency','inventory_complete_declared','coverage','rates','receipts'),'usage ledger')
    require(ledger['format']==LEDGER and ledger['criteria_sha256']==criteria_pin and ledger['currency']==frozen['criteria']['currency']
            and type(ledger['inventory_complete_declared']) is bool,'Usage ledger scope changed')
    currency=ledger['currency'];ids=set(frozen['case_ids']);coverage=coverage_index(ledger['coverage'],ids)
    rates=price_table(ledger['rates'],currency);rows=ledger['receipts']
    require(isinstance(rows,list) and len(rows)<=MAX_RECEIPTS,'Too many request receipts')
    seen_ids,seen_requests=set(),set();normalized_rows=[];grouped=defaultdict(list);models=defaultdict(list);unallocated=[]
    for row in rows:
        r=receipt(row,currency,rates,ids);key=(r['provider'],r['request_id'])
        require(r['receipt_id'] not in seen_ids and key not in seen_requests,'Duplicate provider request or receipt ID')
        seen_ids.add(r['receipt_id']);seen_requests.add(key);normalized_rows.append(r)
        models[r['provider'],r['model']].append(r)
        if r['case_id'] is None:unallocated.append(r)
        else:grouped[r['case_id'],r['arm']].append(r)
    case_rows=[]
    for cid in frozen['case_ids']:
        for arm in ARMS:
            expected=coverage[cid,arm];receipts=grouped[cid,arm];summary=summarize(receipts)
            blockers=[]
            if not ledger['inventory_complete_declared']:blockers.append('inventory_completeness_not_declared')
            if unallocated:blockers.append('unallocated_requests_present')
            if expected is None:blockers.append('expected_request_count_unknown')
            elif expected!=len(receipts):blockers.append('request_count_mismatch')
            if summary['unknown_cost_receipts']:blockers.append('request_cost_unknown')
            amount=as_fraction(summary['complete_declared_receipt_cost_minor']);component=None
            if not blockers:
                require(amount is not None,'Internal incomplete cost')
                rounded=ceil(amount)
                require(rounded<=pilot.MAX_COST,'Case cost exceeds pilot component bound')
                basis='declared_zero' if expected==0 else 'billed' if all(r['cost_basis']=='billed' for r in receipts) else 'estimated'
                component={'minor_units':rounded,'basis':basis}
            case_rows.append({'case_id':cid,'arm':arm,'expected_request_count':expected,'summary':summary,
                              'cost_candidate':component,'blockers':blockers})
    body={'format':FORMAT,'criteria_sha256':criteria_pin,'ledger_sha256':pilot.digest(ledger),
          'rate_snapshot_sha256':pilot.digest(ledger['rates']),'currency':currency,
          'inventory_complete_declared':ledger['inventory_complete_declared'],
          'overall':summarize(normalized_rows),'unallocated':summarize(unallocated),
          'by_model':[{'provider':key[0],'model':key[1],**summarize(values)} for key,values in sorted(models.items())],
          'cases':case_rows,'receipts':normalized_rows,
          'provider_receipts_verified':False,'price_sources_verified':False,'billing_verified':False,
          'allocation_verified':False,'inventory_completeness_verified':False,
          'token_savings_verified':False,'realized_savings_verified':False,'execution_authorized':False,
          'interpretation':'Usage-only operator declarations. Cached and reasoning tokens are not counted twice. Billed declarations take precedence over estimates; unknowns and unallocated requests block case cost import. Rates are declared snapshots, not current prices. Round up once per case-arm to currency minor units. No provider requests or verified savings.'}
    report={**body,'report_sha256':pilot.digest(body)}
    # A reference to this exact report is attached by the caller when importing
    # a model component. Keep the report digest independent of its own value.
    require(len(json.dumps(report,ensure_ascii=False,allow_nan=False).encode())<=MAX_BYTES,'Reconciliation exceeds byte budget')
    return report


def model_components(report,expected_pin):
    require(isinstance(report,dict) and report.get('format')==FORMAT and pin(expected_pin)
            and report.get('report_sha256')==expected_pin and
            pilot.digest({k:v for k,v in report.items() if k!='report_sha256'})==expected_pin
            and report.get('execution_authorized') is False,'Usage report changed')
    return [{'case_id':r['case_id'],'arm':r['arm'],'currency':report['currency'],
             'model':{**r['cost_candidate'],'source_sha256':expected_pin}}
            for r in report['cases'] if r['cost_candidate'] is not None]


def template(frozen,criteria_pin,plan):
    pilot.validate_criteria(frozen,criteria_pin,plan)
    return {'format':LEDGER,'criteria_sha256':criteria_pin,'currency':frozen['criteria']['currency'],
            'inventory_complete_declared':False,'coverage':[{'case_id':cid,'arm':arm,'expected_request_count':None}
                for cid in frozen['case_ids'] for arm in ARMS],'rates':[],'receipts':[]}


def load(path):
    p=Path(path);require(p.is_file() and not p.is_symlink(),'Expected regular local file')
    with p.open('rb') as f:raw=f.read(MAX_BYTES+1)
    require(0<len(raw)<=MAX_BYTES,'File exceeds byte budget')
    def pairs(items):
        result={}
        for key,value in items:
            require(key not in result,'Duplicate JSON key');result[key]=value
        return result
    def constant(_):raise ValueError('Nonfinite JSON')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_constant=constant)


def save(path,value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=2).encode()
    require(len(raw)<=MAX_BYTES,'Output exceeds byte budget')
    fd=os.open(Path(path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    for command in ('template','reconcile','components'):
        p=sub.add_parser(command);p.add_argument('--output',required=True);p.add_argument('--confirm-local',action='store_true',required=True)
        if command=='components':
            p.add_argument('--report',required=True);p.add_argument('--report-sha256',required=True)
        else:
            p.add_argument('--criteria',required=True);p.add_argument('--criteria-sha256',required=True);p.add_argument('--plan',required=True)
            if command=='reconcile':p.add_argument('--ledger',required=True)
    a=parser.parse_args(argv)
    try:
        if a.command=='components':result=model_components(load(a.report),a.report_sha256)
        else:
            from . import native_shadow_roster as native
            frozen,plan=load(a.criteria),load(a.plan);native.validate_plan(plan,frozen['plan_sha256'])
            result=template(frozen,a.criteria_sha256,plan) if a.command=='template' else reconcile(frozen,a.criteria_sha256,plan,load(a.ledger))
        save(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,UnicodeError,RecursionError,OverflowError):
        parser.exit(2,'Usage reconciliation refused; check the original local inputs and independent pins.\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
