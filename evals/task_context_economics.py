"""Matched task-context cost and token accounting over retained collector bytes.

This extends the existing ablation scorer, not its experimental design. Cost
and price sources are supplied declarations. No model or provider is called.
"""
from collections import Counter, defaultdict
from fractions import Fraction
import argparse
import json
from pathlib import Path

from shared import ai_native_pilot_decision as pilot
from shared import ai_native_usage as usage

FORMAT = 'openworkgraph.task-context-economics.v1'
SPEC = 'openworkgraph.task-context-economics-cost-spec.v1'
ARMS = ('control','observed','augmented')
FOLDS = ('development','holdout')
EXTRAS = ('human_review','tool','other_runtime')
CONTRASTS = (('control','observed'),('control','augmented'),('observed','augmented'))
MAX_BYTES = 32 * 1024 * 1024
require = pilot.require
exact = pilot.exact
pin = pilot.pin


def fraction(v):
    return usage.as_fraction(v)


def rational(v):
    return usage.rational(v)


def money(value):
    if value is None:
        return None
    exact(value, ('minor_units','basis','source_sha256'), 'cost component')
    require(pilot.integer(value['minor_units'],0,pilot.MAX_COST)
            and value['basis'] in ('billed','allocated','estimated','declared_zero')
            and (value['source_sha256'] is None or pin(value['source_sha256']))
            and (value['basis']!='declared_zero' or value['minor_units']==0)
            and (value['basis'] not in ('billed','allocated') or pin(value['source_sha256'])),
            'Invalid cost component')
    return dict(value)


def validate_plan(frozen,plan_pin):
    from . import task_context_ablation as ablation
    require(isinstance(frozen,dict) and pin(plan_pin)
            and frozen==ablation.plan(frozen['cases'],frozen['settings'],frozen['replicates'])
            and frozen['plan_sha256']==plan_pin,'Exact frozen ablation plan required')
    return {s['slot_id']:s for s in frozen['slots']}


def validate_spec(spec,spec_pin,frozen,plan_pin):
    exact(spec,('format','plan_sha256','currency','provider','rates','slot_costs','fixed_by_fold_arm'), 'cost specification')
    require(spec['format']==SPEC and spec['plan_sha256']==plan_pin and pin(spec_pin)
            and pilot.digest(spec)==spec_pin and usage.name(spec['provider'])
            and isinstance(spec['currency'],str) and len(spec['currency'])==3
            and spec['currency'].isascii() and spec['currency'].isalpha() and spec['currency'].isupper(),
            'Cost specification or independent pin changed')
    rates=usage.price_table(spec['rates'],spec['currency'])
    require(set(rates)<={(spec['provider'],frozen['settings']['model_id'])}, 'Rate row outside frozen model')
    require(isinstance(spec['slot_costs'],list) and len(spec['slot_costs'])<=len(frozen['slots']),'Invalid slot cost inventory')
    slots={s['slot_id'] for s in frozen['slots']}; cost_rows={}
    for r in spec['slot_costs']:
        exact(r,('slot_id','model','extras'),'slot cost row')
        sid=r['slot_id']
        require(sid in slots and sid not in cost_rows,'Unknown or duplicate cost slot')
        exact(r['extras'],EXTRAS,'additional slot costs')
        cost_rows[sid]={'model':money(r['model']),'extras':{k:money(r['extras'][k]) for k in EXTRAS}}
    exact(spec['fixed_by_fold_arm'],FOLDS,'fixed cost folds')
    fixed={}
    for fold in FOLDS:
        exact(spec['fixed_by_fold_arm'][fold],ARMS,'fixed cost arms')
        fixed[fold]={arm:money(spec['fixed_by_fold_arm'][fold][arm]) for arm in ARMS}
    return rates,cost_rows,fixed


def template(frozen,plan_pin,provider,currency):
    validate_plan(frozen,plan_pin)
    require(usage.name(provider),'Invalid provider label')
    body={'format':SPEC,'plan_sha256':plan_pin,'provider':provider,'currency':currency,'rates':[],
          'slot_costs':[{'slot_id':s['slot_id'],'model':None,'extras':dict.fromkeys(EXTRAS)} for s in frozen['slots']],
          'fixed_by_fold_arm':{fold:dict.fromkeys(ARMS) for fold in FOLDS}}
    validate_spec(body,pilot.digest(body),frozen,plan_pin)
    return body


def validate_collected(frozen,plan_pin,collected):
    from . import task_context_ablation as ablation
    exact(collected,('format','report','interrupted_slot_ids','attempts','transport_attested'),'collected evaluation')
    require(collected['format']=='openworkgraph.task-context-collected-evaluation.v1'
            and collected['transport_attested'] is False,'Expected existing local collection')
    rows=collected['attempts']
    require(ablation.score(frozen,plan_pin,rows)==collected['report'],'Collected evaluation changed')
    index={r['slot_id']:r for r in rows}
    interrupted=collected['interrupted_slot_ids']; all_slots={s['slot_id'] for s in frozen['slots']}
    require(isinstance(interrupted,list) and len(set(interrupted))==len(interrupted)
            and all(s in all_slots and s not in index for s in interrupted),'Invalid interrupted inventory')
    return index,set(interrupted)


def inspect_response(snapshot,model_id):
    """The collector provides exact saved bytes; malformed usage stays unknown."""
    if snapshot['response_sha256'] is None:
        return None,'response_not_retained'
    if snapshot['response_usage'] is None:
        return None,'usage_not_reported'
    require(snapshot['response_model']==model_id,'Response model differs from frozen model')
    try:
        return usage.normalize('openai_chat',snapshot['response_usage']),'reported_usage'
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return None,'unsupported_or_inconsistent_usage'


def snapshot_row(row,attempt,slot):
    exact(row,('slot_id','request_sha256','request_bytes','response_sha256','response_bytes',
               'response_model','response_usage','elapsed_ms'),'retained attempt metadata')
    require(row['slot_id']==slot['slot_id'] and row['request_sha256']==slot['request_sha256']
            and pilot.integer(row['request_bytes'],1,1024*1024)
            and (row['response_sha256'] is None or pin(row['response_sha256']))
            and (row['response_bytes'] is None or pilot.integer(row['response_bytes'],1,1024*1024))
            and (row['elapsed_ms'] is None or pilot.integer(row['elapsed_ms'],0,10**9)),
            'Retained request or response metadata differs')
    require((row['response_sha256'] is None)==(row['response_bytes'] is None),'Inconsistent retained response')
    if row['response_sha256'] is None:
        require(row['response_model'] is None and row['response_usage'] is None,'Usage without retained response')
    if attempt['status']=='completed':
        require(row['response_sha256'] is not None,'Completed attempt response missing')
    return row


def make_row(slot,fold,attempt,interrupted,snapshot,declared,prices,model):
    sid=slot['slot_id'];status=attempt['status'] if attempt else 'interrupted' if interrupted else 'missing'
    if attempt:
        snapshot_row(snapshot,attempt,slot)
        reported,usage_status=inspect_response(snapshot,model)
    else:
        reported=None;usage_status='attempt_not_retained'
    buckets,reasoning,extra,notes=reported if reported is not None else (dict.fromkeys(usage.BUCKETS),None,True,[])
    estimated=usage.estimate(buckets,prices,extra)
    model_declared=declared['model'] if declared else None
    # An explicit entered cost is not added to the same token estimate.
    model_cost=Fraction(model_declared['minor_units']) if model_declared is not None else estimated
    model_basis=model_declared['basis'] if model_declared is not None else 'estimated' if estimated is not None else 'unknown'
    extras=declared['extras'] if declared else dict.fromkeys(EXTRAS)
    # Missing attempts may have incurred unknown cost. Even a declared zero
    # cannot substitute for an unobserved attempt disposition in comparisons.
    costs=[model_cost]+[Fraction(v['minor_units']) if v is not None else None for v in extras.values()]
    subtotal=sum((v for v in costs if v is not None),Fraction(0))
    review=attempt.get('review') if attempt else None
    qualified=review['task_success'] and not review['consequential_wrong_action'] if review is not None else False if status in ('failed','timeout') else None
    wrong=review['consequential_wrong_action'] if review is not None else None
    return {'slot_id':sid,'case_id':slot['case_id'],'replicate':slot['replicate'],'fold':fold,'arm':slot['arm'],
            'status':status,'qualified_success':qualified,'consequential_wrong_action':wrong,
            'request_bytes':snapshot['request_bytes'] if snapshot else None,
            'response_bytes':snapshot['response_bytes'] if snapshot else None,
            'response_sha256':snapshot['response_sha256'] if snapshot else None,
            'elapsed_ms':snapshot['elapsed_ms'] if snapshot else None,
            'usage_status':usage_status,'token_buckets':buckets,'reasoning_output_subset':reasoning,
            'usage_notes':notes,'other_billable_usage_unknown':extra,
            'model_cost_basis':model_basis,'declared_model_cost':model_declared,
            'estimated_model_cost_minor':rational(estimated),'chosen_model_cost_minor':rational(model_cost),
            'extra_costs':extras,'known_cost_subtotal_minor':rational(subtotal),
            'unknown_cost_components':sum(c is None for c in costs),
            'complete_declared_slot_cost_minor':rational(subtotal) if all(c is not None for c in costs) and attempt else None}


def measure(rows,key):
    values=[r[key] for r in rows]
    subtotal=sum(v for v in values if v is not None)
    unknown=sum(v is None for v in values)
    return {'known_subtotal':subtotal,'unknown_slots':unknown,'complete_total':subtotal if not unknown else None}


def summary(rows,fixed):
    n=len(rows)
    known=sum((fraction(r['known_cost_subtotal_minor']) for r in rows),Fraction(0))
    costs=[fraction(r['complete_declared_slot_cost_minor']) for r in rows]
    fixed_value=Fraction(fixed['minor_units']) if fixed is not None else None
    if fixed_value is not None:known+=fixed_value
    total=sum(costs,Fraction(0))+fixed_value if n and all(c is not None for c in costs) and fixed_value is not None else None
    qualified=sum(r['qualified_success'] is True for r in rows)
    unknown=sum(r['qualified_success'] is None for r in rows)
    wrong=sum(r['consequential_wrong_action'] is True for r in rows)
    wrong_unknown=sum(r['consequential_wrong_action'] is None for r in rows)
    token_summary={k:measure([{'v':r['token_buckets'][k]} for r in rows],'v') for k in usage.BUCKETS}
    return {'planned_slots':n,'dispositions':dict(Counter(r['status'] for r in rows)),
            'qualified_success_lower':pilot.ratio(qualified,n),'qualified_success_upper':pilot.ratio(qualified+unknown,n),
            'consequential_wrong_action_lower':pilot.ratio(wrong,n),'consequential_wrong_action_upper':pilot.ratio(wrong+wrong_unknown,n),
            'request_bytes':measure(rows,'request_bytes'),'response_bytes':measure(rows,'response_bytes'),
            'elapsed_ms':measure(rows,'elapsed_ms'),'token_buckets':token_summary,
            'reasoning_output_subset':measure(rows,'reasoning_output_subset'),
            'usage_dispositions':dict(Counter(r['usage_status'] for r in rows)),
            'model_cost_bases':dict(Counter(r['model_cost_basis'] for r in rows)),
            'fixed_cost':fixed,'known_cost_subtotal_minor':rational(known),
            'unknown_slot_costs':sum(c is None for c in costs),'fixed_cost_unknown':fixed is None,
            'complete_declared_cost_minor':rational(total),
            'cost_per_qualified_success_minor':rational(total/qualified) if total is not None and qualified and not unknown else None}


def input_tokens(r):
    counts=[r['token_buckets'][k] for k in usage.BUCKETS if k!='output']
    return None if any(v is None for v in counts) else sum(counts)


def paired_metric(pairs, getter):
    deltas=[]
    for left,right in pairs:
        a,b=getter(left),getter(right)
        if a is not None and b is not None:deltas.append(b-a)
    return {'paired_known':len(deltas),'planned_pairs':len(pairs),'unknown_pairs':len(pairs)-len(deltas),
            'sum_right_minus_left':rational(sum(deltas,Fraction(0))) if deltas else None,
            'mean_right_minus_left':rational(sum(deltas,Fraction(0))/len(deltas)) if deltas else None}


def contrasts(rows,summaries):
    cells={(r['case_id'],r['replicate'],r['arm']):r for r in rows}
    pair_keys=sorted({(r['case_id'],r['replicate']) for r in rows}); result={}
    for left,right in CONTRASTS:
        pairs=[(cells[cid,rep,left],cells[cid,rep,right]) for cid,rep in pair_keys]
        l,r=summaries[left],summaries[right]
        a,b=fraction(l['cost_per_qualified_success_minor']),fraction(r['cost_per_qualified_success_minor'])
        result[right+'_vs_'+left]={
            'request_bytes':paired_metric(pairs,lambda x:x['request_bytes']),
            'input_tokens':paired_metric(pairs,input_tokens),
            'output_tokens':paired_metric(pairs,lambda x:x['token_buckets']['output']),
            'elapsed_ms':paired_metric(pairs,lambda x:x['elapsed_ms']),
            'complete_slot_cost_minor':paired_metric(pairs,lambda x:fraction(x['complete_declared_slot_cost_minor'])),
            'qualified_success':paired_metric(pairs,lambda x:None if x['qualified_success'] is None else int(x['qualified_success'])),
            'wrong_action':paired_metric(pairs,lambda x:None if x['consequential_wrong_action'] is None else int(x['consequential_wrong_action'])),
            'full_population_cost_per_qualified_success_delta_minor':rational(b-a) if a is not None and b is not None else None}
    return result


def analyze(frozen,plan_pin,collected,snapshots,spec,spec_pin):
    slots=validate_plan(frozen,plan_pin)
    attempts,interrupted=validate_collected(frozen,plan_pin,collected)
    rates,cost_rows,fixed=validate_spec(spec,spec_pin,frozen,plan_pin)
    require(isinstance(snapshots,list) and len(snapshots)==len(attempts),'Snapshot population differs from collected attempts')
    index={}
    for row in snapshots:
        require(isinstance(row,dict) and row.get('slot_id') in attempts and row['slot_id'] not in index,'Unknown or duplicate retained metadata')
        index[row['slot_id']]=row
    model=frozen['settings']['model_id'];folds={c['case_id']:c['fold'] for c in frozen['cases']}
    rows=[]
    for sid,slot in slots.items():
        rows.append(make_row(slot,folds[slot['case_id']],attempts.get(sid),sid in interrupted,index.get(sid),
                             cost_rows.get(sid),rates.get((spec['provider'],model)),model))
    groups={}
    for fold in FOLDS:
        members=[r for r in rows if r['fold']==fold]
        summaries={arm:summary([r for r in members if r['arm']==arm],fixed[fold][arm]) for arm in ARMS}
        groups[fold]={'arms':summaries,'matched_contrasts':contrasts(members,summaries)}
    body={'format':FORMAT,'plan_sha256':plan_pin,'collected_sha256':pilot.digest(collected),
          'retained_metadata_sha256':pilot.digest(snapshots),'cost_spec_sha256':spec_pin,
          'provider_label':spec['provider'],'model_id':model,'currency':spec['currency'],
          'planned_slots':len(slots),'recorded_attempts':len(attempts),'interrupted_slots':len(interrupted),
          'by_fold':groups,'slots':rows,'model_invoked_by_economics':False,'transport_attested':False,
          'billing_verified':False,'reviewer_independence_verified':False,'token_consumption_verified':False,
          'model_context_use_attested':False,'cost_sources_verified':False,'causal_effect_verified':False,
          'superiority_claimed':False,'execution_authorized':False,
          'interpretation':'Matched differences are right minus left on known pairs; missing pairs are explicit. Byte counts are retained request bytes, not token counts. Token counts are response-reported; quality is submitted review. Cost includes all declared components and one fixed amount per fold-arm; unknown slots block full-population cost per success. No actual provider invoice or causal benefit is verified.'}
    result={**body,'report_sha256':pilot.digest(body)}
    require(len(json.dumps(result,ensure_ascii=False,allow_nan=False).encode())<=MAX_BYTES,'Economics report exceeds byte budget')
    return result


def retained_metadata(frozen,plan_pin,root,collected):
    """Read exact retained metadata without returning prompts or response content."""
    from . import task_context_collector as collector
    attempts,_=validate_collected(frozen,plan_pin,collected)
    root=collector.root_dir(root); slots={s['slot_id']:s for s in frozen['slots']};rows=[]
    for sid,attempt in attempts.items():
        dest=root/sid
        require(dest.is_dir() and not dest.is_symlink(),'Invalid attempt directory')
        receipt=collector.decode(collector.load(dest/'receipt.json',collector.MAX_MANIFEST))
        require(receipt.get('plan_sha256')==plan_pin and receipt.get('slot_id')==sid
                and receipt.get('status')==attempt['status'] and receipt.get('output_sha256')==attempt['output_sha256'],
                'Attempt receipt changed during economics review')
        req=collector.load(dest/'request.json',collector.MAX_REQUEST)
        require(collector.sha(req)==slots[sid]['request_sha256'],'Saved request changed')
        rp=receipt.get('response_sha256');response_bytes=None;response_model=None;response_usage=None
        if rp is not None:
            raw=collector.load(dest/'response.json',collector.MAX_REPLY)
            require(collector.sha(raw)==rp,'Saved response changed');response_bytes=len(raw)
            try:
                value=collector.decode(raw)
                if isinstance(value,dict):
                    # Reject content-bearing or unexpected usage metadata later
                    # in normalization; nothing from messages is copied.
                    response_model=value.get('model')
                    response_usage=value.get('usage')
            except (ValueError,TypeError,RecursionError,OverflowError):
                pass
        rows.append({'slot_id':sid,'request_sha256':collector.sha(req),'request_bytes':len(req),
                     'response_sha256':rp,'response_bytes':response_bytes,'response_model':response_model,
                     'response_usage':response_usage,'elapsed_ms':receipt.get('elapsed_ms')})
    return rows


def evaluate(frozen,plan_pin,root,reviews,spec,spec_pin):
    from . import task_context_collector as collector
    collected=collector.collect(frozen,plan_pin,root,reviews)
    snapshots=retained_metadata(frozen,plan_pin,root,collected)
    result=analyze(frozen,plan_pin,collected,snapshots,spec,spec_pin)
    require(collector.collect(frozen,plan_pin,root,reviews)==collected
            and retained_metadata(frozen,plan_pin,root,collected)==snapshots,'Attempt metadata changed during review')
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    for command in ('template','review'):
        p=sub.add_parser(command);p.add_argument('--plan',required=True);p.add_argument('--plan-sha256',required=True)
        p.add_argument('--output',required=True);p.add_argument('--confirm-local',action='store_true',required=True)
        if command=='template':p.add_argument('--provider',required=True);p.add_argument('--currency',required=True)
        else:
            for k in ('directory','reviews','cost-spec','cost-spec-sha256'):p.add_argument('--'+k,required=True)
    a=parser.parse_args(argv)
    try:
        frozen=usage.load(a.plan)
        if a.command=='template':result=template(frozen,a.plan_sha256,a.provider,a.currency)
        else:result=evaluate(frozen,a.plan_sha256,a.directory,usage.load(a.reviews),usage.load(a.cost_spec),a.cost_spec_sha256)
        usage.save(a.output,result)
    except (ValueError,TypeError,KeyError,OSError,UnicodeError,RecursionError,OverflowError):
        parser.exit(2,'Economics review refused; check the frozen plan, retained attempts, reviews, cost specification and independent pins.\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
