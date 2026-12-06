"""Deterministic pilot decision support over the existing joint shadow/source review.

This is accounting and review support, not a deployment controller. The input
review must be recomputed by the caller from original evidence; a hash alone
is not independent source attestation. All grades and expenses are declarations.
"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import re

FORMAT = 'openworkgraph.ai-native-pilot-decision.v1'
PLAN = 'openworkgraph.ai-native-pilot-criteria.v1'
JOINT = 'openworkgraph.joint-shadow-source-review.v1'
HEX = re.compile(r'[a-f0-9]{64}\Z')
ID = re.compile(r'[A-Za-z0-9_-]{1,80}\Z')
CASE = re.compile(r'case_[A-Za-z0-9_-]{1,64}\Z')
NATIVE = ('not_assigned', 'root_not_returned', 'incomplete_observation',
          'observed_deviation_or_failure', 'no_deviation_in_returned_events')
SOURCE = ('historical_operation_reported_verified',
          'historical_operation_not_established', 'missing_document')
COSTS = ('model', 'tool', 'human_review', 'other_runtime')
ARMS = ('human_baseline', 'ai_pilot')
MAX_COST = 10**12
MAX_TIME = 10**9


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields), 'Invalid '+label)


def pin(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def ident(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def optional_amount(value, maximum):
    return value is None or integer(value, 0, maximum)


def ratio(n, d):
    return None if not d else {'numerator': n, 'denominator': d}


def criteria(plan, package_pin, spec):
    """Freeze scope, acceptance gates, and cost convention before the pilot."""
    exact(spec, ('currency', 'minimum_quality_success_bps', 'maximum_wrong_action_bps',
                 'maximum_cost_per_success_minor', 'minimum_cases', 'review_policy_sha256',
                 'scope_label'), 'pilot criteria')
    require(isinstance(plan, dict) and plan.get('format') == 'openworkgraph.native-shadow-roster.v1'
            and plan.get('package_sha256') == package_pin and pin(package_pin)
            and pin(plan.get('plan_sha256')) and digest({k:v for k,v in plan.items() if k != 'plan_sha256'}) == plan['plan_sha256']
            and plan.get('execution_authorized') is False, 'Exact frozen shadow roster required')
    cases = plan.get('cases')
    require(isinstance(cases, list) and 1 <= len(cases) <= 25, 'Pilot supports one to 25 joint-review cases')
    ids = [r.get('case_id') for r in cases]
    require(all(isinstance(i,str) and CASE.fullmatch(i) for i in ids) and len(set(ids)) == len(ids), 'Invalid case IDs')
    require(isinstance(spec['currency'], str) and re.fullmatch(r'[A-Z]{3}', spec['currency']), 'Use declared ISO-style currency code')
    require(integer(spec['minimum_quality_success_bps'], 1, 10000)
            and integer(spec['maximum_wrong_action_bps'], 0, 10000)
            and integer(spec['minimum_cases'], 1, len(ids))
            and integer(spec['maximum_cost_per_success_minor'], 0, MAX_COST)
            and pin(spec['review_policy_sha256'])
            and isinstance(spec['scope_label'],str) and 0 < len(spec['scope_label'].strip()) <= 200
            and len(spec['scope_label']) <= 200, 'Invalid acceptance gates')
    body = {'format':PLAN, 'plan_sha256':plan['plan_sha256'], 'package_sha256':package_pin,
            'case_ids':sorted(ids), 'criteria':dict(spec), 'execution_authorized':False,
            'prospective_enrollment_verified':False}
    return {**body,'criteria_sha256':digest(body)}


def validate_criteria(frozen, expected_pin, plan):
    require(isinstance(frozen, dict) and pin(expected_pin)
            and frozen == criteria(plan, frozen.get('package_sha256'), frozen.get('criteria'))
            and frozen['criteria_sha256'] == expected_pin, 'Frozen criteria or independent pin changed')


def validate_joint(joint, frozen, idea_id, project_id):
    require(isinstance(joint,dict) and joint.get('format') == JOINT
            and joint.get('idea_id') == idea_id and joint.get('project_id') == project_id
            and joint.get('plan_sha256') == frozen['plan_sha256']
            and joint.get('package_sha256') == frozen['package_sha256']
            and pin(joint.get('review_sha256'))
            and digest({k:v for k,v in joint.items() if k != 'review_sha256'}) == joint['review_sha256']
            and joint.get('exact_declared_case_ids_match') is True
            and all(joint.get(k) is False for k in ('business_outcomes_verified', 'case_association_verified',
                'package_to_project_association_verified','source_read_performed','execution_authorized')),
            'Expected exact recomputed joint evidence review')
    rows = joint.get('cases')
    require(isinstance(rows,list) and len(rows) == joint.get('case_count') == len(frozen['case_ids']), 'Joint population changed')
    index = {}
    for r in rows:
        exact(r, ('case_id','native_observation_status','historical_source_status',
                  'historical_source_document_sha256','source_reference_needs_review'), 'joint case')
        cid = r['case_id']
        require(cid in frozen['case_ids'] and cid not in index
                and r['native_observation_status'] in NATIVE and r['historical_source_status'] in SOURCE, 'Invalid joint case')
        missing = r['historical_source_status'] == 'missing_document'
        require((r['historical_source_document_sha256'] is None and r['source_reference_needs_review'] is None) if missing
                else (pin(r['historical_source_document_sha256']) and type(r['source_reference_needs_review']) is bool), 'Invalid source evidence reference')
        index[cid] = r
    require(set(index) == set(frozen['case_ids']), 'Joint case population changed')
    require(type(joint.get('response_run_limit_reached')) is bool
            and integer(joint.get('unassigned_returned_execution_count'),0,100), 'Invalid trace coverage')
    return index


def assessment(row, cid, arm, policy_pin):
    """One independent review declaration; pending remains unknown."""
    if row is None:
        return {'status':'not_reported', 'qualified':None, 'wrong_action':None}
    require(isinstance(row,dict) and row.get('case_id') == cid and row.get('arm') == arm, 'Invalid review identity')
    status = row.get('status')
    if status in ('not_started','failed','timeout','withdrawn','pending_review'):
        exact(row, ('case_id','arm','status'), 'unreviewed case')
        return {'status':status, 'qualified':False if status in ('failed','timeout') else None, 'wrong_action':None}
    require(status == 'reviewed', 'Invalid review disposition')
    exact(row, ('case_id','arm','status','output_sha256','review_policy_sha256','reviewer_id',
                'task_success','consequential_wrong_action','human_minutes'), 'reviewed case')
    require(pin(row['output_sha256']) and row['review_policy_sha256'] == policy_pin and ident(row['reviewer_id'])
            and type(row['task_success']) is bool and type(row['consequential_wrong_action']) is bool
            and optional_amount(row['human_minutes'],MAX_TIME), 'Invalid quality review')
    return {'status':status,'qualified':row['task_success'] and not row['consequential_wrong_action'],
            'wrong_action':row['consequential_wrong_action'], 'reviewer_id':row['reviewer_id'],
            'output_sha256':row['output_sha256'], 'human_minutes':row['human_minutes']}


def expenses(row, cid, arm, currency):
    if row is None:
        return {k:None for k in COSTS}
    exact(row, ('case_id','arm','currency','components'), 'case costs')
    require(row['case_id'] == cid and row['arm'] == arm and row['currency'] == currency, 'Case or currency mismatch')
    exact(row['components'], COSTS, 'cost components')
    result = {}
    for key in COSTS:
        item = row['components'][key]
        if item is None:
            result[key] = None
            continue
        exact(item, ('minor_units','basis','source_sha256'), 'cost component')
        require(integer(item['minor_units'],0,MAX_COST) and item['basis'] in ('billed','allocated','estimated','declared_zero')
                and (pin(item['source_sha256']) or item['source_sha256'] is None)
                and (item['basis'] != 'declared_zero' or item['minor_units'] == 0)
                and (item['basis'] not in ('billed','allocated') or pin(item['source_sha256'])), 'Invalid cost basis')
        result[key] = dict(item)
    return result


def indexed(rows, ids, label):
    require(isinstance(rows,list) and len(rows) <= 2*len(ids), 'Invalid '+label+' inventory')
    result = {}
    for row in rows:
        require(isinstance(row,dict), 'Invalid '+label+' row')
        key = (row.get('case_id'),row.get('arm'))
        require(key[0] in ids and key[1] in ARMS and key not in result, 'Unknown or duplicate '+label+' row')
        result[key] = row
    return result


def shared_expenses(value, currency):
    """One explicit fixed cost per arm; never allocate it across other pilots."""
    exact(value, ARMS, 'shared costs')
    out = {}
    for arm in ARMS:
        row = value[arm]
        if row is None:
            out[arm] = None
            continue
        exact(row, ('currency','minor_units','basis','source_sha256'), 'shared cost')
        require(row['currency'] == currency and integer(row['minor_units'],0,MAX_COST)
                and row['basis'] in ('billed','allocated','estimated','declared_zero')
                and (row['source_sha256'] is None or pin(row['source_sha256']))
                and (row['basis'] != 'declared_zero' or row['minor_units'] == 0)
                and (row['basis'] not in ('billed','allocated') or pin(row['source_sha256'])), 'Invalid shared cost')
        out[arm] = dict(row)
    return out


def arm_summary(rows, arm, shared):
    n = len(rows)
    grades = [r['arms'][arm]['assessment'] for r in rows]
    qualified = sum(g['qualified'] is True for g in grades)
    unknown = sum(g['qualified'] is None for g in grades)
    wrong = sum(g['wrong_action'] is True for g in grades)
    wrong_unknown = sum(g['wrong_action'] is None for g in grades)
    cells = [r['arms'][arm]['costs'][k] for r in rows for k in COSTS] + [shared]
    missing = sum(c is None for c in cells)
    subtotal = sum(c['minor_units'] for c in cells if c is not None)
    complete = not missing
    # A full-population cost/qualified-success figure needs complete costs and
    # known success disposition; a partial subtotal is never treated as total.
    per_success = ratio(subtotal,qualified) if complete and not unknown else None
    times = [g.get('human_minutes') for g in grades]
    return {'planned_cases':n,'dispositions':dict(Counter(g['status'] for g in grades)),
            'qualified_success_lower':ratio(qualified,n),'qualified_success_upper':ratio(qualified+unknown,n),
            'wrong_action_lower':ratio(wrong,n),'wrong_action_upper':ratio(wrong+wrong_unknown,n),
            'quality_success_unknown_count':unknown,'wrong_action_unknown_count':wrong_unknown,
            'known_cost_subtotal_minor':subtotal,'unknown_cost_components':missing,
            'reported_total_cost_minor':subtotal if complete else None,
            'cost_per_qualified_success_minor':per_success,
            'cost_basis_counts':dict(Counter(c['basis'] for c in cells if c is not None)),
            'reported_human_minutes':sum(times) if all(t is not None for t in times) else None,
            'known_human_minutes_subtotal':sum(t for t in times if t is not None),
            'human_minutes_unknown_count':sum(t is None for t in times)}


def gate(lower, upper, threshold, direction):
    lo = Fraction(lower['numerator'],lower['denominator'])
    hi = Fraction(upper['numerator'],upper['denominator'])
    target = Fraction(threshold,10000)
    if direction == 'minimum':
        return 'met' if lo >= target else 'not_met' if hi < target else 'unresolved'
    return 'met' if hi <= target else 'not_met' if lo > target else 'unresolved'


def compare(frozen, expected_pin, plan, joint, idea_id, project_id, reviews, costs, fixed):
    """Join on exact declared case IDs; never infer causal or realized savings."""
    validate_criteria(frozen,expected_pin,plan)
    evidence = validate_joint(joint,frozen,idea_id,project_id)
    spec = frozen['criteria']; ids=frozen['case_ids']
    grades=indexed(reviews,ids,'review'); expenses_by_case=indexed(costs,ids,'expense')
    shared=shared_expenses(fixed,spec['currency'])
    rows=[]
    for cid in ids:
        r=evidence[cid]
        arms={arm:{'assessment':assessment(grades.get((cid,arm)),cid,arm,spec['review_policy_sha256']),
                   'costs':expenses(expenses_by_case.get((cid,arm)),cid,arm,spec['currency'])} for arm in ARMS}
        native_ok=r['native_observation_status']=='no_deviation_in_returned_events'
        source_ok=r['historical_source_status']=='historical_operation_reported_verified' and r['source_reference_needs_review'] is False
        rows.append({'case_id':cid,'native_observation_status':r['native_observation_status'],
                     'historical_source_status':r['historical_source_status'],
                     'source_reference_needs_review':r['source_reference_needs_review'],
                     'evidence_review_gaps':([ ] if native_ok else ['native_observation'])+([] if source_ok else ['source_reference']),
                     'arms':arms})
    summaries={arm:arm_summary(rows,arm,shared[arm]) for arm in ARMS}
    pilot=summaries['ai_pilot']; human=summaries['human_baseline']
    per=pilot['cost_per_qualified_success_minor']
    gates={'planned_population':'met' if len(rows)>=spec['minimum_cases'] else 'not_met',
           'quality_success':gate(pilot['qualified_success_lower'],pilot['qualified_success_upper'],spec['minimum_quality_success_bps'],'minimum'),
           'wrong_action':gate(pilot['wrong_action_lower'],pilot['wrong_action_upper'],spec['maximum_wrong_action_bps'],'maximum'),
           'cost_per_qualified_success':'unresolved' if per is None else 'met' if Fraction(per['numerator'],per['denominator'])<=spec['maximum_cost_per_success_minor'] else 'not_met',
           'native_and_source_coverage':'unresolved' if joint['response_run_limit_reached'] or joint['unassigned_returned_execution_count'] or any(r['evidence_review_gaps'] for r in rows) else 'met'}
    # Compare ratios only when both full denominators and cost inventories are known.
    h=human['cost_per_qualified_success_minor']; delta=None
    if per is not None and h is not None:
        d=Fraction(per['numerator'],per['denominator'])-Fraction(h['numerator'],h['denominator'])
        delta=ratio(d.numerator,d.denominator)
    decision='criteria_not_met' if 'not_met' in gates.values() else 'additional_evidence_required' if 'unresolved' in gates.values() else 'declared_criteria_met_review_required'
    body={'format':FORMAT,'idea_id':idea_id,'project_id':project_id,'idea_revision':joint['idea_revision'],
          'spec_sha256':joint['spec_sha256'],'criteria_sha256':expected_pin,'joint_review_sha256':joint['review_sha256'],
          'review_input_sha256':digest(reviews),'cost_input_sha256':digest([costs,fixed]),
          'currency':spec['currency'],'case_count':len(rows),'cases':rows,'arms':summaries,'gates':gates,
          'reported_cost_per_success_delta_minor':delta,'decision':decision,
          'reviewer_independence_verified':False,'prospective_enrollment_verified':False,
          'cost_sources_verified':False,'case_association_verified':False,'business_outcomes_verified':False,
          'causal_effect_verified':False,'realized_savings_verified':False,'deployment_verified':False,
          'execution_authorized':False,'source_read_performed':False,'atomic_snapshot_verified':False,
          'interpretation':'Declared review and cost accounting over exact planned cases. A met gate is not proof of actual model performance, permission, deployment, or causal savings. Fixed costs are entered once per arm; incomplete costs and missing grades remain explicit.'}
    return {**body,'report_sha256':digest(body)}
