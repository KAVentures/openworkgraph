/* Company target inventory and drift reconciliation. Reuses the existing
 * exact local target collector and release history. No client invocation,
 * filesystem write, remote deployment query or permission change.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as P from './implementation_delivery_skill_portfolio.js';
import * as R from './implementation_delivery_skill_release_review.js';
import * as T from './implementation_delivery_skill_target_inspection.js';

export const SCOPE='openworkgraph.native-skill-target-fleet-scope.v1';
export const HISTORY='openworkgraph.native-skill-target-fleet-history.v1';
export const REPORT='openworkgraph.native-skill-target-fleet-report.v1';
export const MAX_TARGETS=100,MAX_RETURNS=400,MAX_BYTES=8*1024*1024-1;
export const EXCLUSIONS=Object.freeze(['target_inventory_not_yet_reviewed','no_company_target_selected','target_access_not_available',
  'separate_environment_review_required','deployment_deferred_by_company']);
export const TARGET_STATES=Object.freeze(['awaiting_target_observation','selected_file_discrepancy','declared_capture_stale',
  'capture_outside_original_window','selected_files_match_current_declared_expectation','release_record_no_longer_current']);
export const ASSIGNMENT_STATES=Object.freeze(['not_current_at_freeze','no_selected_target','release_record_no_longer_current',
  'selected_file_discrepancy','incomplete_target_observations','all_selected_targets_match']);
const FLAGS=['execution_authorized','deployment_verified','production_approval_granted','effective_client_configuration_verified',
  'client_permissions_verified','client_discovery_verified','skill_invocation_verified','business_outcome_verified',
  'actual_target_identity_verified','operator_identity_verified','source_authenticity_verified','external_sharing_authorized',
  'chronology_independently_verified','company_target_population_independently_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const enc=new TextEncoder(),key=r=>r.project_id+'|'+r.skill_name;
const targetKey=r=>key(r)+'|'+r.target_id;
const sort=(a,f)=>a.slice().sort((x,y)=>f(x)<f(y)?-1:f(x)>f(y)?1:0);
const copy=x=>JSON.parse(canonical(x));
const time=(x,min=0)=>integer(x,min,P.MAX_MINUTE,'declared UTC minute');
const counts=(rows,k,states)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[k]===s).length]));
function budget(x){need(enc.encode(canonical(x)).byteLength<=MAX_BYTES,'Target fleet artifact exceeds local document budget.');}
function safeName(v){need(typeof v==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(v)&&!v.includes('--'),'Invalid selected skill name.');}
function nullablePin(v){if(v!==null)pin(v);}
function ordered(rows,f,label){need(equal(rows,sort(rows,f)),label+' order differs.');}
async function verifyBasis(b){
  const {scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin,release,releasePin}=b;
  await R.verifyReleaseStatus(release,releasePin,scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin);
}
function freezeLineage(b){
  return {scope_sha256:b.scopePin,portfolio_ledger_sha256:b.ledgerPin,portfolio_ledger_event_count:b.ledger.events.length,
    portfolio_report_sha256:b.reportPin,release_history_sha256:b.historyPin,release_history_event_count:b.history.events.length,
    release_policy_version_count:b.history.policy_versions.length,company_policy_sha256:b.policyPin,release_status_sha256:b.releasePin,
    release_review_minute:b.release.declared_review_minute};
}
function requestLineage(r){return Object.fromEntries(Object.keys({
  scope_sha256:0,portfolio_ledger_sha256:0,portfolio_ledger_event_count:0,portfolio_report_sha256:0,
  release_history_sha256:0,release_history_event_count:0,release_policy_version_count:0,company_policy_sha256:0,
  release_status_sha256:0,release_review_minute:0}).map(k=>[k,r[k]]));}
function validateExclusion(e){
  exact(e,['project_id','skill_name','reason','review_record_sha256'],'explicit no-selected-target declaration');
  ident(e.project_id,'opaque project');safeName(e.skill_name);need(EXCLUSIONS.includes(e.reason),'Unknown target inventory exclusion reason.');
  pin(e.review_record_sha256);return e;
}
function targetProjection(r){
  return {project_id:r.project_id,skill_name:r.skill_name,target_id:r.target_id,target_binding_sha256:r.target_binding_sha256,
    request_sha256:r.request_sha256,assignment_sha256:r.assignment_sha256,decision_sha256:r.decision_sha256,
    desired_package_sha256:r.desired_package_sha256,desired_skill_sha256:r.desired_skill_sha256,
    declared_issued_minute:r.declared_issued_minute,maximum_capture_age_minutes:r.maximum_capture_age_minutes};
}
function scopeProjection(b,requests,exclusions){
  const ex=index(exclusions,key,'explicit target exclusion'),by=new Map();
  for(const r of requests){const k=key(r.request);if(!by.has(k))by.set(k,[]);by.get(k).push(r.request);}
  const rows=b.release.rows.map(r=>{
    const current=r.release_state==='declared_release_current',selected=by.get(key(r))??[],excluded=ex.get(key(r));
    need(current?((selected.length>0)!==!!excluded):!selected.length&&!excluded,
      'Every current release must have selected targets or one explicit exclusion; other assignments cannot select targets.');
    for(const t of selected)need(t.assignment_sha256===r.current_assignment_sha256&&t.decision_sha256===r.latest_decision_sha256&&
      t.desired_package_sha256===r.desired_package_sha256,'Selected target does not match exact frozen release assignment.');
    return {project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
      frozen_release_state:r.release_state,frozen_assignment_sha256:r.current_assignment_sha256,frozen_decision_sha256:r.latest_decision_sha256,
      selected_target_count:current&&selected.length?selected.length:null,
      no_selected_target:excluded?copy(excluded):null};
  });
  const known=new Set(rows.map(key));
  need(requests.every(x=>known.has(key(x.request)))&&exclusions.every(e=>known.has(key(e))),'Target selection is outside frozen company scope.');
  return sort(rows,key);
}
async function validateRequests(requests,lineage){
  need(Array.isArray(requests)&&requests.length<=MAX_TARGETS,'Invalid bounded target request population.');
  const ids=new Map(),bindings=new Map(),seen=new Set(),requestPins=new Set();
  for(const e of requests){
    exact(e,['request','request_sha256'],'original independently pinned target request');
    const r=await T.inspectTargetRequest(e.request,e.request_sha256);
    need(equal(requestLineage(r),lineage),'All target requests must originate from the exact frozen release review.');
    const k=targetKey(r);need(!seen.has(k)&&!requestPins.has(e.request_sha256),'Duplicate target assignment or request.');seen.add(k);requestPins.add(e.request_sha256);
    // One target label must bind the same local root across different skills.
    // Different labels cannot multiply the same retained private binding.
    need(!ids.has(r.target_id)||ids.get(r.target_id)===r.target_binding_sha256,'Target label maps to different private bindings.');
    need(!bindings.has(r.target_binding_sha256)||bindings.get(r.target_binding_sha256)===r.target_id,'One binding is assigned multiple target labels.');
    ids.set(r.target_id,r.target_binding_sha256);bindings.set(r.target_binding_sha256,r.target_id);
  }
  ordered(requests,x=>targetKey(x.request),'Selected target requests');
}
function specBody(spec){
  exact(spec,['coordinator_id','inventory_review_sha256','declared_frozen_minute','exclusions','requests'],'reviewed company target inventory declaration');
  ident(spec.coordinator_id,'opaque target fleet coordinator');pin(spec.inventory_review_sha256);
  need(Array.isArray(spec.exclusions)&&spec.exclusions.length<=P.MAX_ASSIGNMENTS,'Invalid bounded exclusion inventory.');
  for(const e of spec.exclusions)validateExclusion(e);index(spec.exclusions,key,'explicit target exclusion');
}
function scopeStats(rows,requests){
  return {assignment_count:rows.length,current_release_assignment_count:rows.filter(r=>r.frozen_release_state==='declared_release_current').length,
    assignments_with_selected_targets:rows.filter(r=>r.selected_target_count!==null).length,
    assignments_without_selected_targets:rows.filter(r=>r.no_selected_target!==null).length,
    selected_target_assignment_count:requests.length,distinct_declared_target_count:new Set(requests.map(e=>e.request.target_id)).size};
}
async function freezeVerified(b,spec){
  specBody(spec);const lineage=freezeLineage(b);
  time(spec.declared_frozen_minute,lineage.release_review_minute);
  need(Array.isArray(spec.requests)&&spec.requests.length<=MAX_TARGETS,'Invalid bounded target request population.');
  const requests=sort(spec.requests,x=>targetKey(x.request));
  await validateRequests(requests,lineage);
  await T.verifyTargetRequestsAtBasis(b,requests);
  need(requests.every(e=>e.request.declared_issued_minute<=spec.declared_frozen_minute&&
    spec.declared_frozen_minute<e.request.declared_release_valid_until_minute),'Target inventory frozen outside a selected request release window.');
  const exclusions=sort(spec.exclusions,key),rows=scopeProjection(b,requests,exclusions);
  const v=await seal(SCOPE,{...lineage,coordinator_id:spec.coordinator_id,inventory_review_sha256:spec.inventory_review_sha256,
    declared_frozen_minute:spec.declared_frozen_minute,rows,requests:copy(requests),...scopeStats(rows,requests),
    full_original_assignment_population_included:true,unselected_target_population_unknown:true,
    private_target_bindings_included:false,original_file_contents_included:false,declared_time_only:true,...flags()},'fleet_scope_sha256');
  budget(v);return v;
}
export async function makeTargetFleetScope(b,spec,confirmed){
  need(confirmed===true,'Explicit complete company target inventory review required.');
  await verifyBasis(b);return freezeVerified(b,spec);
}
async function historicalBasis(b,v){
  need(v.scope_sha256===b.scopePin&&v.portfolio_ledger_event_count<=b.ledger.events.length&&
    v.release_history_event_count<=b.history.events.length&&v.release_policy_version_count<=b.history.policy_versions.length,
    'Target fleet scope is outside retained original history.');
  const ledger=await P.makePortfolioLedger(b.scope,b.scopePin,b.ledger.events.slice(0,v.portfolio_ledger_event_count),true);
  need(ledger.ledger_sha256===v.portfolio_ledger_sha256,'Target fleet original portfolio prefix differs.');
  const report=await P.makePortfolioReport(b.scope,b.scopePin,ledger,ledger.ledger_sha256,v.release_review_minute,true);
  need(report.report_sha256===v.portfolio_report_sha256,'Target fleet original portfolio report differs.');
  const versions=b.history.policy_versions.slice(0,v.release_policy_version_count),p=versions.at(-1);
  need(p?.policy_sha256===v.company_policy_sha256,'Target fleet original policy differs.');
  const history=await R.makeReleaseHistory(b.scope,b.scopePin,ledger,ledger.ledger_sha256,p.policy,p.policy_sha256,
    b.history.events.slice(0,v.release_history_event_count),true,versions);
  need(history.history_sha256===v.release_history_sha256,'Target fleet original company decision history differs.');
  const release=await R.makeReleaseStatus(b.scope,b.scopePin,ledger,ledger.ledger_sha256,report,report.report_sha256,p.policy,p.policy_sha256,
    history,history.history_sha256,true);
  need(release.report_sha256===v.release_status_sha256,'Target fleet original release report differs.');
  return {scope:b.scope,scopePin:b.scopePin,ledger,ledgerPin:ledger.ledger_sha256,report,reportPin:report.report_sha256,
    policy:p.policy,policyPin:p.policy_sha256,history,historyPin:history.history_sha256,release,releasePin:release.report_sha256};
}
async function checkedScope(b,v,expected){
  budget(v);await verify(v,expected,SCOPE,'fleet_scope_sha256');
  const original=await historicalBasis(b,v);
  const spec={coordinator_id:v.coordinator_id,inventory_review_sha256:v.inventory_review_sha256,declared_frozen_minute:v.declared_frozen_minute,
    exclusions:v.rows.filter(r=>r.no_selected_target!==null).map(r=>r.no_selected_target),requests:v.requests};
  need(equal(v,await freezeVerified(original,spec)),'Exact target fleet scope differs from complete original assignment inventory.');
  return original;
}
export async function verifyTargetFleetScope(b,v,expected){
  await verifyBasis(b);await checkedScope(b,v,expected);return v;
}
/* Returns use the existing complete target checkpoint. Revisions must
 * extend its exact ordered captures; partial target updates do not erase
 * other targets or prior adverse captures. */
async function replay(v,events){
  need(Array.isArray(events)&&events.length<=MAX_RETURNS,'Invalid bounded fleet return history.');
  const by=index(v.requests,e=>e.request_sha256,'frozen target request'),latest=new Map(),seen=new Set(),captureOwner=new Map();
  for(const e of events){
    exact(e,['checkpoint','checkpoint_sha256','declared_received_minute','supersedes_checkpoint_sha256'],'retained target checkpoint return');
    nullablePin(e.supersedes_checkpoint_sha256);
    const c=await T.inspectTargetCheckpoint(e.checkpoint,e.checkpoint_sha256);
    const expected=by.get(c.request_sha256);
    need(expected&&equal(c.request,expected.request),'Returned checkpoint is outside exact frozen target inventory.');
    need(c.capture_count>0,'An empty target checkpoint is not an observation return.');
    need(!seen.has(e.checkpoint_sha256),'Duplicate target checkpoint return.');seen.add(e.checkpoint_sha256);
    time(e.declared_received_minute,Math.max(v.declared_frozen_minute,c.captures.at(-1).capture.declared_capture_finished_minute));
    const prior=latest.get(c.request_sha256);
    need(e.supersedes_checkpoint_sha256===(prior?.checkpoint_sha256??null),'Stale or unrelated target checkpoint supersession.');
    if(prior)need(e.declared_received_minute>prior.declared_received_minute&&
      c.capture_count>prior.checkpoint.capture_count&&T.extendsTargetCheckpoint(prior.checkpoint,c),
      'A new target return must extend its exact previous observation history.');
    for(const x of c.captures){
      const run=x.capture.run_id;
      need(!captureOwner.has(run)||captureOwner.get(run)===c.request_sha256,'A capture run ID appears under unrelated target requests.');
      captureOwner.set(run,c.request_sha256);
    }
    latest.set(c.request_sha256,e);
  }
  return latest;
}
async function historyDoc(v,p,events,latest){
  const result=await seal(HISTORY,{scope_sha256:v.scope_sha256,fleet_scope_sha256:p,events:copy(events),
    retained_return_count:events.length,returned_target_assignment_count:latest.size,
    retained_capture_count:[...latest.values()].reduce((n,e)=>n+e.checkpoint.capture_count,0),
    original_private_target_bindings_included:false,original_file_contents_included:false,declared_time_only:true,...flags()},'fleet_history_sha256');
  budget(result);return result;
}
export async function makeTargetFleetHistory(b,v,p,events,confirmed){
  need(confirmed===true,'Explicit complete target fleet return history retention required.');
  await verifyTargetFleetScope(b,v,p);budget(events);return historyDoc(v,p,events,await replay(v,events));
}
async function checkedHistory(v,p,h,hPin){
  budget(h);await verify(h,hPin,HISTORY,'fleet_history_sha256');
  const latest=await replay(v,h.events);
  need(equal(h,await historyDoc(v,p,h.events,latest)),'Exact target fleet history differs from retained observations.');return latest;
}
export async function inspectTargetFleetHistory(b,v,p,h,hPin){
  await verifyTargetFleetScope(b,v,p);await checkedHistory(v,p,h,hPin);return h;
}
export async function appendTargetFleetReturn(b,v,p,h,hPin,event,confirmed){
  need(confirmed===true,'Explicit target fleet return and supersession retention required.');
  await verifyTargetFleetScope(b,v,p);await checkedHistory(v,p,h,hPin);
  need(h.events.length<MAX_RETURNS,'Target fleet history full; retain it and start a reviewed new scope.');
  const events=[...h.events,copy(event)];budget(events);
  return historyDoc(v,p,events,await replay(v,events));
}
export function extendsTargetFleetHistory(old,next){
  return old.fleet_scope_sha256===next.fleet_scope_sha256&&old.events.length<=next.events.length&&old.events.every((e,i)=>equal(e,next.events[i]));
}
export function previousCheckpointPin(h,checkpoint){
  return h.events.filter(e=>e.checkpoint.request_sha256===checkpoint.request_sha256).at(-1)?.checkpoint_sha256??null;
}
function currentMatches(r,request){
  return r.release_state==='declared_release_current'&&r.current_assignment_sha256===request.assignment_sha256&&
    r.latest_decision_sha256===request.decision_sha256&&r.latest_decision_policy_sha256===request.company_policy_sha256;
}
function summarizeTarget(request,event,current,at){
  const captures=event?.checkpoint.captures.map(e=>e.capture)??[],last=captures.at(-1)??null;
  const age=last?at-last.declared_capture_finished_minute:null,fresh=age!==null&&age<=request.maximum_capture_age_minutes;
  const matches=currentMatches(current,request);
  const state=!matches?TARGET_STATES[5]:!last?TARGET_STATES[0]:!last.all_selected_file_expectations_match?TARGET_STATES[1]:
    !fresh?TARGET_STATES[2]:!last.capture_within_original_declared_release_window?TARGET_STATES[3]:TARGET_STATES[4];
  return {...targetProjection(request),current_release_state:current.release_state,current_decision_sha256:current.latest_decision_sha256,
    original_release_record_current:matches,target_state:state,capture_count:captures.length,latest_checkpoint_sha256:event?.checkpoint_sha256??null,
    latest_capture_sha256:last?.capture_sha256??null,latest_capture_finished_minute:last?.declared_capture_finished_minute??null,
    latest_capture_age_minutes:age,latest_selected_files_match:last?.all_selected_file_expectations_match??null,
    latest_discrepant_slots:last?last.rows.filter(r=>r.match_state!=='matches_expected').map(r=>({slot:r.slot,match_state:r.match_state})):[],
    latest_skill_directory_state:last?.skill_directory_state??null,historical_discrepancy_capture_count:captures.filter(c=>!c.all_selected_file_expectations_match).length,
    latest_capture_within_declared_age_limit:fresh,actual_target_identity_verified:false};
}
function assignmentRow(frozen,current,targets){
  const currentAtFreeze=frozen.frozen_release_state==='declared_release_current';
  let state=!currentAtFreeze?ASSIGNMENT_STATES[0]:!targets.length?ASSIGNMENT_STATES[1]:
    targets.some(t=>t.target_state===TARGET_STATES[5])?ASSIGNMENT_STATES[2]:
    targets.some(t=>t.target_state===TARGET_STATES[1])?ASSIGNMENT_STATES[3]:
    targets.some(t=>t.target_state!==TARGET_STATES[4])?ASSIGNMENT_STATES[4]:ASSIGNMENT_STATES[5];
  return {...frozen,current_release_state:current.release_state,current_decision_sha256:current.latest_decision_sha256,
    current_release_not_in_frozen_selection:current.release_state==='declared_release_current'&&
      (!currentAtFreeze||frozen.frozen_decision_sha256!==current.latest_decision_sha256||
        frozen.frozen_assignment_sha256!==current.current_assignment_sha256),
    assignment_target_state:state,returned_target_count:targets.filter(t=>t.capture_count>0).length,
    target_state_counts:counts(targets,'target_state',TARGET_STATES),
    historical_discrepancy_capture_count:targets.reduce((n,t)=>n+t.historical_discrepancy_capture_count,0),
    unselected_target_population_unknown:true};
}
export async function makeTargetFleetReport(b,v,p,h,hPin,confirmed){
  need(confirmed===true,'Explicit complete target fleet reconciliation required.');
  await verifyTargetFleetScope(b,v,p);
  const latest=await checkedHistory(v,p,h,hPin),at=b.release.declared_review_minute;
  need(at>=v.declared_frozen_minute&&h.events.every(e=>e.declared_received_minute<=at),'Fleet review precedes frozen inventory or retained return.');
  const current=index(b.release.rows,key,'current frozen assignment'),by=new Map(),targets=[];
  for(const e of v.requests){
    const r=e.request,c=current.get(key(r));need(c,'Original assignment missing from current scope.');
    const t=summarizeTarget(r,latest.get(e.request_sha256),c,at);targets.push(t);
    if(!by.has(key(r)))by.set(key(r),[]);by.get(key(r)).push(t);
  }
  const rows=v.rows.map(r=>assignmentRow(r,current.get(key(r)),by.get(key(r))??[]));
  const result=await seal(REPORT,{scope_sha256:v.scope_sha256,fleet_scope_sha256:p,fleet_history_sha256:hPin,
    current_release_status_sha256:b.releasePin,current_company_policy_sha256:b.policyPin,declared_review_minute:at,
    assignment_count:rows.length,selected_target_assignment_count:targets.length,returned_target_assignment_count:latest.size,
    distinct_declared_target_count:v.distinct_declared_target_count,retained_capture_count:targets.reduce((n,t)=>n+t.capture_count,0),
    historical_discrepancy_capture_count:targets.reduce((n,t)=>n+t.historical_discrepancy_capture_count,0),
    assignments_requiring_new_selection_count:rows.filter(r=>r.current_release_not_in_frozen_selection).length,
    assignment_state_counts:counts(rows,'assignment_target_state',ASSIGNMENT_STATES),target_state_counts:counts(targets,'target_state',TARGET_STATES),
    rows,targets,unselected_target_population_unknown:true,selected_file_match_is_not_deployment:true,
    original_private_target_bindings_included:false,original_file_contents_included:false,declared_time_only:true,...flags()},'report_sha256');
  budget(result);return result;
}
export async function verifyTargetFleetReport(b,v,p,h,hPin,report,expected){
  budget(report);await verify(report,expected,REPORT,'report_sha256');
  need(equal(report,await makeTargetFleetReport(b,v,p,h,hPin,true)),'Exact target fleet report differs from original evidence.');return report;
}
