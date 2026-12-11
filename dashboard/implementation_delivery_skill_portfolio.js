/* Company-level implementation portfolio. No raw cases or project packages
 * need to leave their authorized project custodian. Central reconciliation
 * validates independent pins, lineage, denominators and declared summaries;
 * it does not reconstruct the original private project evidence.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as M from './implementation_delivery_skill_mixed_fleet.js';
import * as D from './implementation_delivery_skill_shadow_decision.js';

export const SCOPE='openworkgraph.native-skill-implementation-portfolio-scope.v1';
export const PROJECT='openworkgraph.native-skill-implementation-portfolio-project-return.v1';
export const LEDGER='openworkgraph.native-skill-implementation-portfolio-ledger.v1';
export const REPORT='openworkgraph.native-skill-implementation-portfolio-report.v1';
export const MAX_ASSIGNMENTS=300,MAX_PROJECTS=50,MAX_RETURNS=400,MAX_MINUTE=1000000000;
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const SHADOW_STATES=['not_applicable','requires_mixed_return','requires_exact_outer_receipt','requires_independent_final_pin',
  'requires_fresh_exact_file_observation','requires_matching_declared_current_audit','candidate_for_separate_shadow_design'];
const ELIGIBLE=SHADOW_STATES.at(-1);
const ORIGINAL_ACTIONS=['not_selected','request_new_audit','preview_missing_install','preview_version_upgrade','inspect_manually',
  'manual_client_evaluation','separate_invocation_and_outcome_checks','defer'];
const PREVIEW=new Set(['preview_missing_install','preview_version_upgrade']);
export const STAGES=Object.freeze(['outside_preview_path','remediation_evidence_required','awaiting_project_review',...D.STATES]);
const FLAGS=['production_approval_granted','execution_authorized','deployment_verified','business_outcome_verified',
  'policy_compliance_verified','causal_improvement_verified','source_authenticity_verified','independent_reviewer_identity_verified',
  'project_identity_verified','external_sharing_authorized','chronology_independently_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const CASE_TYPES=['representative','exception','boundary','negative_control'];
const key=r=>r.project_id+'|'+r.skill_name;
const sort=(rows,fn)=>rows.slice().sort((a,b)=>fn(a)<fn(b)?-1:fn(a)>fn(b)?1:0);
const copy=x=>JSON.parse(canonical(x));
const counts=(rows,k,states)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[k]===s).length]));
function budget(x){need(enc.encode(canonical(x)).byteLength<=MAX_BYTES,'Portfolio artifact exceeds local document budget.');}
function safeName(v){need(typeof v==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(v)&&!v.includes('--'),'Invalid exact skill name.');}
function nullablePin(v,label){if(v!==null)pin(v,label);}
function countMap(v,keys,n,label){
  exact(v,keys,label);for(const k of keys)integer(v[k],0,n,label);
  need(Object.values(v).reduce((a,b)=>a+b,0)===n,'Portfolio '+label+' does not match denominator.');
}
function checkFlags(v){need(FLAGS.every(k=>v[k]===false),'Portfolio artifact asserts unsupported authority.');}
function requireSorted(rows,fn,label){need(equal(rows,sort(rows,fn)),label+' order differs.');}
function validReasons(rows,n){
  need(Array.isArray(rows)&&rows.length<=100,'Invalid bounded reason inventory.');
  index(rows,r=>r.code,'reason code');
  for(const r of rows){
    exact(r,['code','case_count'],'reason count');
    need(typeof r.code==='string'&&/^[a-z][a-z0-9_]{0,100}$/.test(r.code),'Invalid reason code.');
    D.implementationReviewReason(r.code);integer(r.case_count,1,n,'reason case count');
  }
  requireSorted(rows,r=>r.code,'Reason');
}
function nullableMinute(v){if(v!==null)integer(v,0,MAX_MINUTE,'declared due minute');}
function scopeProjection(report){
  return sort(report.rows.map(r=>({
    project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
    selected_action:r.selected_action,shadow_design_state:r.shadow_design_state,
    following_audit_sha256:r.following_audit_sha256,following_capture_sha256:r.following_capture_sha256
  })),key);
}
function scopeCounts(rows){
  return {assignment_count:rows.length,project_count:new Set(rows.map(r=>r.project_id)).size,
    eligible_assignment_count:rows.filter(r=>r.shadow_design_state===ELIGIBLE).length,
    eligible_project_count:new Set(rows.filter(r=>r.shadow_design_state===ELIGIBLE).map(r=>r.project_id)).size,
    shadow_design_counts:counts(rows,'shadow_design_state',SHADOW_STATES)};
}
export async function makePortfolioScope(inputs,ledger,ledgerPin,report,reportPin,confirmed){
  need(confirmed===true,'Explicit complete fleet portfolio scope required.');
  await M.verifyMixedFleetReport(report,reportPin,inputs,ledger,ledgerPin);
  const rows=scopeProjection(report);
  const result=await seal(SCOPE,{mixed_fleet_report_sha256:reportPin,mixed_ledger_sha256:ledgerPin,
    baseline_sha256:report.baseline_sha256,following_checkpoint_sha256:report.following_checkpoint_sha256,
    following_review_minute:report.following_review_minute,rows,...scopeCounts(rows),
    full_frozen_fleet_assignment_population:true,original_private_library_included:false,
    contains_private_instruction_text:false,scope_origin_independently_verified:false,...flags()},'scope_sha256');
  await inspectPortfolioScope(result,result.scope_sha256);return result;
}
export async function inspectPortfolioScope(v,expected){
  budget(v);await verify(v,expected,SCOPE,'scope_sha256');
  exact(v,['format','mixed_fleet_report_sha256','mixed_ledger_sha256','baseline_sha256','following_checkpoint_sha256',
    'following_review_minute','rows','assignment_count','project_count','eligible_assignment_count','eligible_project_count',
    'shadow_design_counts','full_frozen_fleet_assignment_population','original_private_library_included','contains_private_instruction_text',
    'scope_origin_independently_verified',...FLAGS,'scope_sha256'],'portfolio scope');
  checkFlags(v);
  for(const k of ['mixed_fleet_report_sha256','mixed_ledger_sha256','baseline_sha256','following_checkpoint_sha256'])pin(v[k],k);
  integer(v.following_review_minute,0,MAX_MINUTE,'declared fleet review minute');
  need(v.full_frozen_fleet_assignment_population===true&&v.original_private_library_included===false&&
    v.contains_private_instruction_text===false&&v.scope_origin_independently_verified===false,'Unexpected portfolio scope assertions.');
  need(Array.isArray(v.rows)&&v.rows.length<=MAX_ASSIGNMENTS,'Invalid bounded portfolio assignment population.');
  index(v.rows,key,'frozen portfolio assignment');
  for(const r of v.rows){
    exact(r,['project_id','skill_name','desired_package_sha256','selected_action','shadow_design_state',
      'following_audit_sha256','following_capture_sha256'],'frozen portfolio assignment');
    ident(r.project_id,'opaque project');safeName(r.skill_name);pin(r.desired_package_sha256);
    need(ORIGINAL_ACTIONS.includes(r.selected_action),'Invalid original review action.');
    need(PREVIEW.has(r.selected_action)===(r.shadow_design_state!=='not_applicable'),'Original preview action and shadow design state conflict.');
    need(SHADOW_STATES.includes(r.shadow_design_state),'Unknown original shadow design state.');
    nullablePin(r.following_audit_sha256);nullablePin(r.following_capture_sha256);
    if(r.shadow_design_state===ELIGIBLE){pin(r.following_audit_sha256);pin(r.following_capture_sha256);}
  }
  requireSorted(v.rows,key,'Portfolio assignment');
  const c=scopeCounts(v.rows);
  need(c.project_count<=MAX_PROJECTS&&Object.entries(c).every(([k,n])=>equal(v[k],n)),'Portfolio scope counts differ from assignment inventory.');
  return v;
}
export async function verifyPortfolioScope(v,expected,inputs,ledger,ledgerPin,report,reportPin){
  await inspectPortfolioScope(v,expected);
  need(equal(v,await makePortfolioScope(inputs,ledger,ledgerPin,report,reportPin,true)),'Portfolio scope differs from complete original fleet evidence.');
  return v;
}
function assertLocalLineage(scope,inputs){
  const r=inputs.roster,h=inputs.handoff;
  need(r.mixed_fleet_report_sha256===scope.mixed_fleet_report_sha256&&h.mixed_fleet_report_sha256===scope.mixed_fleet_report_sha256&&
    h.baseline_sha256===scope.baseline_sha256&&h.mixed_ledger_sha256===scope.mixed_ledger_sha256&&
    r.following_checkpoint_sha256===scope.following_checkpoint_sha256&&h.following_checkpoint_sha256===scope.following_checkpoint_sha256,
    'Project review belongs to another frozen fleet scope.');
  const rows=scope.rows.filter(x=>x.project_id===r.project_id),by=index(rows,x=>x.skill_name,'scoped assignment');
  for(const s of r.skills){
    const row=by.get(s.skill_name);
    need(row&&row.shadow_design_state===ELIGIBLE&&row.desired_package_sha256===s.desired_package_sha256&&
      row.following_audit_sha256===r.following_audit_sha256&&row.following_capture_sha256===r.following_capture_sha256,
      'Project review skill is outside the exact eligible frozen assignment.');
  }
}
function actionProjection(row){
  if(!row)return null;
  return {action:row.action,owner_id:row.owner_id,action_review_sha256:row.action_review_sha256,
    declared_due_minute:row.declared_due_minute};
}
function skillProjection(review,s,action){
  const rows=review.rows.filter(r=>r.skill_name===s.skill_name),reasonCounts=new Map();
  for(const c of rows)for(const reason of new Set(c.reasons.map(r=>r.code)))reasonCounts.set(reason,(reasonCounts.get(reason)??0)+1);
  return {skill_name:s.skill_name,desired_package_sha256:s.desired_package_sha256,desired_skill_sha256:s.desired_skill_sha256,
    case_count:rows.length,returned_case_count:rows.filter(r=>r.return_sha256!==null).length,
    case_state_counts:s.case_state_counts,case_type_counts:s.case_type_counts,review_state:s.review_state,
    suggested_actions:s.suggested_actions,reason_counts:sort([...reasonCounts].map(([code,case_count])=>({code,case_count})),r=>r.code),
    selected_action:actionProjection(action)};
}
export async function makeProjectReturn(scope,scopePin,inputs,entries,report,reportPin,review,reviewPin,sourceEvidence,action,actionPin,spec,confirmed){
  need(confirmed===true,'Explicit selected project summary retention required.');
  await inspectPortfolioScope(scope,scopePin);
  await D.verifyImplementationReview(review,reviewPin,inputs,entries,report,reportPin,sourceEvidence);
  assertLocalLineage(scope,inputs);
  if(action!==null)await D.verifyImplementationActionHandoff(action,actionPin,inputs,entries,report,reportPin,review,reviewPin,sourceEvidence);
  else need(actionPin===null,'Action handoff pin without original handoff.');
  exact(spec,['custodian_id','review_record_sha256','declared_review_minute'],'project summary declaration');
  ident(spec.custodian_id,'opaque project custodian');pin(spec.review_record_sha256,'independent project summary review');
  integer(spec.declared_review_minute,scope.following_review_minute,MAX_MINUTE,'declared project review minute');
  const rows=sort(review.skills.map(s=>skillProjection(review,s,action?.rows.find(r=>r.skill_name===s.skill_name))),r=>r.skill_name);
  const result=await seal(PROJECT,{scope_sha256:scopePin,mixed_fleet_report_sha256:scope.mixed_fleet_report_sha256,
    project_id:inputs.roster.project_id,roster_sha256:inputs.rosterPin,shadow_design_handoff_sha256:inputs.handoffPin,
    following_audit_sha256:inputs.roster.following_audit_sha256,following_capture_sha256:inputs.roster.following_capture_sha256,
    case_report_sha256:reportPin,implementation_review_sha256:reviewPin,action_handoff_sha256:actionPin,
    review_rule_version:review.review_rule_version,...spec,rows,skill_count:rows.length,
    case_count:rows.reduce((n,r)=>n+r.case_count,0),returned_case_count:rows.reduce((n,r)=>n+r.returned_case_count,0),
    selected_action_count:rows.filter(r=>r.selected_action!==null).length,
    original_project_evidence_recomputed_by_exporter:true,original_project_evidence_included:false,
    private_instruction_text_included:false,source_record_contents_included:false,original_case_ids_included:false,
    raw_observation_events_included:false,declared_time_only:true,...flags()},'project_return_sha256');
  await inspectProjectReturn(scope,scopePin,result,result.project_return_sha256);
  return result;
}
function inspectSkillSummary(r){
  exact(r,['skill_name','desired_package_sha256','desired_skill_sha256','case_count','returned_case_count',
    'case_state_counts','case_type_counts','review_state','suggested_actions','reason_counts','selected_action'],'project skill summary');
  safeName(r.skill_name);pin(r.desired_package_sha256);pin(r.desired_skill_sha256);
  integer(r.case_count,1,100,'frozen skill cases');integer(r.returned_case_count,0,r.case_count,'returned skill cases');
  countMap(r.case_state_counts,D.STATES,r.case_count,'case states');countMap(r.case_type_counts,CASE_TYPES,r.case_count,'case types');
  need(r.case_type_counts.representative>=1,'Selected skill lacks declared representative case.');
  need(r.review_state===D.STATES.find(s=>r.case_state_counts[s]>0),'Skill review state does not preserve highest priority case.');
  need(r.case_state_counts[D.STATES[3]]<=r.returned_case_count&&
    r.case_count-r.returned_case_count<=r.case_state_counts[D.STATES[2]],'Skill return counts conflict with review states.');
  need(Array.isArray(r.suggested_actions)&&r.suggested_actions.length>=1&&equal(r.suggested_actions,D.ACTIONS.filter(a=>r.suggested_actions.includes(a))),
    'Invalid canonical suggested action inventory.');
  if(r.review_state===D.STATES[3])need(equal(r.suggested_actions,['prepare_company_review']),'Candidate action inventory conflicts.');
  else need(!r.suggested_actions.includes('prepare_company_review'),'Unresolved skill cannot request company review.');
  if(r.review_state===D.STATES[0])need(r.suggested_actions.includes('investigate'),'Observed risk action missing.');
  if(r.review_state===D.STATES[1])need(r.suggested_actions.includes('revise_skill'),'Revision action missing.');
  validReasons(r.reason_counts,r.case_count);
  const types=r.reason_counts.map(x=>({...D.implementationReviewReason(x.code),count:x.case_count}));
  const highest=types.some(x=>x.severity==='investigate')?D.STATES[0]:types.some(x=>x.severity==='revise')?D.STATES[1]:types.length?D.STATES[2]:D.STATES[3];
  need(highest===r.review_state,'Reason priority differs from declared skill state.');
  need(equal(r.suggested_actions,types.length?D.ACTIONS.filter(a=>types.some(t=>t.suggested_action===a)):['prepare_company_review']),'Suggested actions differ from reported reason counts.');
  const upper=(s)=>types.filter(x=>x.severity===s).reduce((n,x)=>n+x.count,0),lower=s=>Math.max(0,...types.filter(x=>x.severity===s).map(x=>x.count));
  const risk=r.case_state_counts[D.STATES[0]],revise=r.case_state_counts[D.STATES[1]],missingState=r.case_state_counts[D.STATES[2]];
  need(risk>=lower('investigate')&&risk<=upper('investigate')&&revise<=upper('revise')&&risk+revise>=lower('revise')&&
    missingState<=upper('missing')&&risk+revise+missingState>=lower('missing'),'Reason counts cannot support declared case states.');
  const missing=r.reason_counts.find(x=>x.code==='missing_case_return')?.case_count??0;
  need(missing===r.case_count-r.returned_case_count,'Missing return reason differs from denominator.');
  if(r.review_state===D.STATES[3])need(r.reason_counts.length===0,'Candidate cannot hide unresolved reasons.');
  else need(r.reason_counts.length>0,'Unresolved skill lacks reason counts.');
  if(r.selected_action!==null){
    const a=r.selected_action;
    exact(a,['action','owner_id','action_review_sha256','declared_due_minute'],'selected next review action');
    need(r.suggested_actions.includes(a.action),'Selected action does not match declared worklist.');
    if(r.review_state===D.STATES[0])need(a.action==='investigate','Risk cannot be bypassed by lower-priority action.');
    ident(a.owner_id,'opaque action owner');pin(a.action_review_sha256);nullableMinute(a.declared_due_minute);
  }
  return r;
}
export async function inspectProjectReturn(scope,scopePin,v,expected){
  await inspectPortfolioScope(scope,scopePin);budget(v);await verify(v,expected,PROJECT,'project_return_sha256');
  exact(v,['format','scope_sha256','mixed_fleet_report_sha256','project_id','roster_sha256','shadow_design_handoff_sha256',
    'following_audit_sha256','following_capture_sha256','case_report_sha256','implementation_review_sha256','action_handoff_sha256',
    'review_rule_version','custodian_id','review_record_sha256','declared_review_minute','rows','skill_count','case_count','returned_case_count',
    'selected_action_count','original_project_evidence_recomputed_by_exporter','original_project_evidence_included',
    'private_instruction_text_included','source_record_contents_included','original_case_ids_included','raw_observation_events_included',
    'declared_time_only',...FLAGS,'project_return_sha256'],'project implementation return');
  checkFlags(v);
  need(v.scope_sha256===scopePin&&v.mixed_fleet_report_sha256===scope.mixed_fleet_report_sha256,'Project return belongs to another portfolio scope.');
  for(const k of ['roster_sha256','shadow_design_handoff_sha256','following_audit_sha256','following_capture_sha256','case_report_sha256',
    'implementation_review_sha256','review_record_sha256'])pin(v[k],k);
  nullablePin(v.action_handoff_sha256);ident(v.project_id,'opaque project');ident(v.custodian_id,'opaque custodian');
  need(v.review_rule_version==='conservative_positive_or_selected_state_v2','Unsupported project review rule version.');
  integer(v.declared_review_minute,scope.following_review_minute,MAX_MINUTE,'declared project review minute');
  need(v.original_project_evidence_recomputed_by_exporter===true&&v.declared_time_only===true&&
    ['original_project_evidence_included','private_instruction_text_included','source_record_contents_included',
      'original_case_ids_included','raw_observation_events_included'].every(k=>v[k]===false),'Unexpected project return disclosure assertion.');
  const eligible=scope.rows.filter(r=>r.project_id===v.project_id&&r.shadow_design_state===ELIGIBLE);
  const by=index(eligible,r=>r.skill_name,'eligible project scope');
  need(Array.isArray(v.rows)&&v.rows.length>0&&v.rows.length<=eligible.length,'Invalid project return skill population.');
  index(v.rows,r=>r.skill_name,'returned skill');
  for(const r of v.rows){
    inspectSkillSummary(r);const s=by.get(r.skill_name);
    need(s&&s.desired_package_sha256===r.desired_package_sha256&&s.following_audit_sha256===v.following_audit_sha256&&
      s.following_capture_sha256===v.following_capture_sha256,'Returned skill version or audit differs from frozen scope.');
  }
  requireSorted(v.rows,r=>r.skill_name,'Project return skill');
  const cases=v.rows.reduce((n,r)=>n+r.case_count,0),returned=v.rows.reduce((n,r)=>n+r.returned_case_count,0),
    selected=v.rows.filter(r=>r.selected_action!==null).length;
  need(cases<=100&&v.skill_count===v.rows.length&&v.case_count===cases&&v.returned_case_count===returned&&
    v.selected_action_count===selected&&(selected===0)===(v.action_handoff_sha256===null),'Project return counts or selected action handoff differ.');
  return v;
}
/* Latest state is tracked per assignment, not per project. A later subset
 * cannot erase other skills reviewed earlier in the same project.
 * Every changed assignment names its prior exact project-return digest.
 */
async function replay(scope,scopePin,events){
  need(Array.isArray(events)&&events.length<=MAX_RETURNS,'Invalid bounded portfolio history.');
  const latest=new Map(),seen=new Set(),reviewVersions=new Map();
  for(const ev of events){
    exact(ev,['project_return','project_return_sha256','declared_received_minute','supersedes'],'portfolio retained return');
    const v=await inspectProjectReturn(scope,scopePin,ev.project_return,ev.project_return_sha256);
    integer(ev.declared_received_minute,v.declared_review_minute,MAX_MINUTE,'declared received minute');
    need(!seen.has(ev.project_return_sha256),'Duplicate project return.');seen.add(ev.project_return_sha256);
    need(Array.isArray(ev.supersedes)&&ev.supersedes.length===v.rows.length,'Supersession must cover every returned assignment.');
    const supersedes=index(ev.supersedes,r=>r.skill_name,'superseded assignment');
    requireSorted(ev.supersedes,r=>r.skill_name,'Supersession');
    const reviewKey=v.project_id+'|'+v.implementation_review_sha256;
    const priorReview=reviewVersions.get(reviewKey);
    if(priorReview){
      // Reusing the same review can add/change owner actions but cannot
      // report different case counts, findings, or evidence lineage.
      const evidenceView=x=>({roster:x.roster_sha256,report:x.case_report_sha256,
        rows:x.rows.map(r=>Object.fromEntries(Object.entries(r).filter(([k])=>k!=='selected_action')))});
      need(equal(evidenceView(priorReview),evidenceView(v)),'Same implementation review reports inconsistent evidence.');
    }else reviewVersions.set(reviewKey,v);
    for(const r of v.rows){
      const k=key({...r,project_id:v.project_id}),prior=latest.get(k),s=supersedes.get(r.skill_name);
      exact(s,['skill_name','prior_project_return_sha256'],'superseded assignment');nullablePin(s.prior_project_return_sha256);
      need(s.prior_project_return_sha256===(prior?.event.project_return_sha256??null),'Stale or unrelated assignment supersession.');
      if(prior)need(ev.declared_received_minute>prior.event.declared_received_minute&&
        v.declared_review_minute>=prior.event.project_return.declared_review_minute,'Superseding assignment declares older evidence or receipt.');
      latest.set(k,{event:ev,row:r});
    }
  }
  return latest;
}
async function ledgerDocument(scope,scopePin,events,latest){
  const result=await seal(LEDGER,{scope_sha256:scopePin,assignment_count:scope.assignment_count,retained_return_count:events.length,
    current_reviewed_assignment_count:latest.size,events:copy(events),original_project_evidence_included:false,
    contains_sensitive_opaque_references:true,declared_time_only:true,...flags()},'ledger_sha256');
  budget(result);return result;
}
export async function makePortfolioLedger(scope,scopePin,events,confirmed){
  need(confirmed===true,'Explicit portfolio history retention required.');
  await inspectPortfolioScope(scope,scopePin);budget(events);
  return ledgerDocument(scope,scopePin,events,await replay(scope,scopePin,events));
}
async function ledgerBasis(scope,scopePin,ledger,ledgerPin){
  budget(ledger);await verify(ledger,ledgerPin,LEDGER,'ledger_sha256');await inspectPortfolioScope(scope,scopePin);
  const latest=await replay(scope,scopePin,ledger.events),rebuilt=await ledgerDocument(scope,scopePin,ledger.events,latest);
  need(equal(rebuilt,ledger),'Portfolio history differs from exact retained assignments.');
  return latest;
}
export async function inspectPortfolioLedger(scope,scopePin,ledger,ledgerPin){
  await ledgerBasis(scope,scopePin,ledger,ledgerPin);return ledger;
}
export async function appendProjectReturn(scope,scopePin,ledger,ledgerPin,spec,confirmed){
  need(confirmed===true,'Explicit project return retention and supersession required.');
  await ledgerBasis(scope,scopePin,ledger,ledgerPin);
  need(ledger.events.length<MAX_RETURNS,'Portfolio history is full; retain it and review a new scope.');
  return makePortfolioLedger(scope,scopePin,[...ledger.events,copy(spec)],true);
}
export function currentSupersession(ledger,projectReturn){
  return projectReturn.rows.map(r=>{
    const prior=ledger.events.filter(e=>e.project_return.project_id===projectReturn.project_id&&e.project_return.rows.some(s=>s.skill_name===r.skill_name)).at(-1);
    return {skill_name:r.skill_name,prior_project_return_sha256:prior?.project_return_sha256??null};
  });
}
function dueState(action,minute){
  if(action===null)return 'unassigned';
  if(action.declared_due_minute===null)return 'no_declared_due';
  return action.declared_due_minute<minute?'past_declared_due':action.declared_due_minute===minute?'due_at_review_minute':'future_declared_due';
}
function portfolioRow(r,current,minute,history){
  const base={...r,reviewed_case_count:null,returned_case_count:null,missing_case_count:null,case_state_counts:null,
    latest_project_return_sha256:null,implementation_review_sha256:null,roster_sha256:null,latest_declared_received_minute:null,
    selected_next_action:null,reason_counts:[],source_originals_recomputed_by_portfolio:false,
    retained_review_count:history.length,historical_risk_return_count:history.filter(x=>x.row.review_state===D.STATES[0]).length};
  if(!current)return {...base,stage:r.shadow_design_state==='not_applicable'?STAGES[0]:r.shadow_design_state===ELIGIBLE?STAGES[2]:STAGES[1],
    action_due_state:'unassigned'};
  const {event,row}=current,v=event.project_return;
  return {...base,stage:row.review_state,reviewed_case_count:row.case_count,returned_case_count:row.returned_case_count,
    missing_case_count:row.case_count-row.returned_case_count,case_state_counts:row.case_state_counts,
    latest_project_return_sha256:event.project_return_sha256,implementation_review_sha256:v.implementation_review_sha256,
    roster_sha256:v.roster_sha256,latest_declared_received_minute:event.declared_received_minute,
    selected_next_action:row.selected_action,reason_counts:row.reason_counts,action_due_state:dueState(row.selected_action,minute)};
}
export function summarizePortfolioRows(rows){
  const reviewed=rows.filter(r=>r.latest_project_return_sha256!==null),sum=k=>reviewed.reduce((n,r)=>n+r[k],0);
  const assigned=rows.filter(r=>r.selected_next_action!==null);
  const owners=sort([...new Set(assigned.map(r=>r.selected_next_action.owner_id))].map(owner_id=>{
    const own=assigned.filter(r=>r.selected_next_action.owner_id===owner_id);
    return {owner_id,assignment_count:own.length,risk_assignment_count:own.filter(r=>r.stage===D.STATES[0]).length,
      past_declared_due_count:own.filter(r=>r.action_due_state==='past_declared_due').length};
  }),r=>r.owner_id);
  return {assignment_count:rows.length,reviewed_assignment_count:reviewed.length,
    eligible_unreviewed_assignment_count:rows.filter(r=>r.stage===STAGES[2]).length,
    reviewed_case_count:sum('reviewed_case_count'),returned_case_count:sum('returned_case_count'),missing_case_count:sum('missing_case_count'),
    stage_counts:counts(rows,'stage',STAGES),action_due_counts:counts(rows,'action_due_state',['unassigned','no_declared_due','past_declared_due','due_at_review_minute','future_declared_due']),
    assigned_action_count:assigned.length,assignments_with_historical_risk_count:rows.filter(r=>r.historical_risk_return_count>0).length,owners};
}
export async function makePortfolioReport(scope,scopePin,ledger,ledgerPin,minute,confirmed){
  need(confirmed===true,'Explicit complete portfolio reconciliation required.');
  integer(minute,scope.following_review_minute,MAX_MINUTE,'declared portfolio review minute');
  const latest=await ledgerBasis(scope,scopePin,ledger,ledgerPin);
  need(ledger.events.every(e=>e.declared_received_minute<=minute),'Portfolio review precedes retained return.');
  const history=new Map();
  for(const event of ledger.events)for(const row of event.project_return.rows){
    const k=key({...row,project_id:event.project_return.project_id});if(!history.has(k))history.set(k,[]);history.get(k).push({event,row});
  }
  const rows=scope.rows.map(r=>portfolioRow(r,latest.get(key(r)),minute,history.get(key(r))??[]));
  const result=await seal(REPORT,{scope_sha256:scopePin,ledger_sha256:ledgerPin,mixed_fleet_report_sha256:scope.mixed_fleet_report_sha256,
    declared_review_minute:minute,project_count:scope.project_count,eligible_assignment_count:scope.eligible_assignment_count,
    ...summarizePortfolioRows(rows),rows,case_counts_are_assignment_scoped_not_unique_people:true,
    unknown_case_population_for_unreviewed_assignments:true,original_project_evidence_recomputed_by_portfolio:false,
    source_truth_independently_verified:false,declared_time_only:true,...flags()},'report_sha256');
  budget(result);return result;
}
export async function verifyPortfolioReport(v,expected,scope,scopePin,ledger,ledgerPin){
  budget(v);await verify(v,expected,REPORT,'report_sha256');
  need(equal(v,await makePortfolioReport(scope,scopePin,ledger,ledgerPin,v.declared_review_minute,true)),'Exact portfolio report differs.');
  return v;
}
