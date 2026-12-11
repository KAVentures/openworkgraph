/* Company-controlled release review. OWG retains externally declared review
 * decisions about an exact skill version and project, not execution grants.
 * No provider is contacted, no policy is inferred, and no deployment occurs.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as P from './implementation_delivery_skill_portfolio.js';

export const POLICY='openworkgraph.native-skill-company-release-policy.v1';
export const DOSSIER='openworkgraph.native-skill-company-release-dossier.v1';
export const CONTROL='openworkgraph.native-skill-company-control-review.v1';
export const DECISION='openworkgraph.native-skill-company-release-decision.v1';
export const BUNDLE='openworkgraph.native-skill-company-release-return.v1';
export const HISTORY='openworkgraph.native-skill-company-release-history.v1';
export const REPORT='openworkgraph.native-skill-company-release-status.v1';
export const DOMAINS=Object.freeze(['original_project_evidence','current_policy_and_project','production_tool_scope','company_authorization',
  'rollback_and_monitoring','independent_source_and_outcome','historical_risk_disposition']);
export const CONTROL_STATES=Object.freeze(['satisfied_declared','blocked_declared','unresolved']);
export const DECISIONS=Object.freeze(['release_recorded','defer','reject','suspend','revoke']);
export const CURRENT_STATES=Object.freeze(['not_candidate','candidate_without_selected_action','awaiting_company_decision','declared_release_current',
  'declared_release_expired','declared_deferred','declared_rejected','declared_suspended','declared_revoked','prior_decision_stale']);
export const TYPES=Object.freeze(['representative','exception','boundary','negative_control']);
export const MAX_HISTORY=400,MAX_REVIEW_PINS=20;
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder(),CANDIDATE='candidate_for_separate_company_review';
const FLAGS=['execution_authorized','deployment_verified','production_approval_granted','actual_company_authority_verified','reviewer_identity_verified',
  'source_authenticity_verified','business_outcome_verified','policy_compliance_verified','external_sharing_authorized',
  'chronology_independently_verified','client_permissions_verified','case_representativeness_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const key=r=>r.project_id+'|'+r.skill_name;
const sort=(rows,fn)=>rows.slice().sort((a,b)=>fn(a)<fn(b)?-1:fn(a)>fn(b)?1:0);
const copy=x=>JSON.parse(canonical(x));
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Company release artifact exceeds local document budget.');}
function checkFlags(v){need(FLAGS.every(k=>v[k]===false),'Company release artifact asserts unsupported authority.');}
function name(v){need(typeof v==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(v)&&!v.includes('--'),'Invalid selected skill name.');}
function time(v,min=0){return integer(v,min,P.MAX_MINUTE,'declared UTC minute');}
function nullablePin(v){if(v!==null)pin(v);}
function pins(v,min=1,max=MAX_REVIEW_PINS){
  need(Array.isArray(v)&&v.length>=min&&v.length<=max,'Invalid bounded review evidence digest inventory.');
  for(const p of v)pin(p);
  need(new Set(v).size===v.length&&equal(v,v.slice().sort()),'Review digests must be distinct and sorted.');
}
function policyBody(spec){
  exact(spec,['policy_id','policy_record_sha256','policy_reviewer_id','policy_review_sha256','minimum_case_counts',
    'minimum_distinct_control_reviewers','maximum_release_minutes','maximum_control_age_minutes'],'company release policy declaration');
  ident(spec.policy_id,'opaque policy ID');ident(spec.policy_reviewer_id,'opaque policy reviewer');
  pin(spec.policy_record_sha256,'original company policy');pin(spec.policy_review_sha256,'independent policy review');
  exact(spec.minimum_case_counts,TYPES,'minimum declared case coverage');
  for(const t of TYPES)integer(spec.minimum_case_counts[t],t==='representative'?1:0,100,'minimum case count');
  need(Object.values(spec.minimum_case_counts).reduce((a,b)=>a+b,0)<=100,'Required case population exceeds a frozen roster.');
  integer(spec.minimum_distinct_control_reviewers,2,DOMAINS.length,'minimum distinct control reviewer labels');
  integer(spec.maximum_release_minutes,1,525600,'maximum declared release validity minutes');
  integer(spec.maximum_control_age_minutes,1,525600,'maximum declared control age minutes');
  return {...copy(spec),company_policy_semantics_verified:false,declared_policy_only:true,...flags()};
}
export async function makeReleasePolicy(spec,confirmed){
  need(confirmed===true,'Explicit company release policy declaration required.');
  return seal(POLICY,policyBody(spec),'policy_sha256');
}
export async function inspectReleasePolicy(v,expected){
  budget(v);await verify(v,expected,POLICY,'policy_sha256');
  const spec=Object.fromEntries(['policy_id','policy_record_sha256','policy_reviewer_id','policy_review_sha256','minimum_case_counts',
    'minimum_distinct_control_reviewers','maximum_release_minutes','maximum_control_age_minutes'].map(k=>[k,v[k]]));
  need(equal(v,await makeReleasePolicy(spec,true)),'Company release policy differs from exact declaration.');
  return v;
}
/* Extract exact current evidence from the verified original portfolio
 * history, including case-type counts omitted from the aggregate report. */
function originalAssignment(ledger,r){
  const event=ledger.events.find(e=>e.project_return_sha256===r.latest_project_return_sha256);
  need(event&&event.project_return.project_id===r.project_id,'Original project return missing.');
  const skill=event.project_return.rows.find(s=>s.skill_name===r.skill_name);
  need(skill&&skill.desired_package_sha256===r.desired_package_sha256&&skill.review_state===r.stage,'Original skill review differs.');
  return {event,skill};
}
function riskReturns(ledger,r){
  return ledger.events.filter(e=>e.project_return.project_id===r.project_id&&e.project_return.rows.some(s=>s.skill_name===r.skill_name&&
    s.review_state==='investigate_observed_risk')).map(e=>e.project_return_sha256);
}
export function coverageDeficits(counts,minimum){
  exact(counts,TYPES,'declared case type counts');exact(minimum,TYPES,'required case type counts');
  for(const t of TYPES){integer(counts[t],0,100,'declared case count');integer(minimum[t],t==='representative'?1:0,100,'required case count');}
  return TYPES.filter(t=>counts[t]<minimum[t]).map(case_type=>({case_type,observed_count:counts[case_type],required_count:minimum[case_type],
    deficit:minimum[case_type]-counts[case_type]}));
}
function currentIdentity(scopePin,r){
  return {scope_sha256:scopePin,project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
    project_return_sha256:r.latest_project_return_sha256,implementation_review_sha256:r.implementation_review_sha256,
    roster_sha256:r.roster_sha256,following_audit_sha256:r.following_audit_sha256,following_capture_sha256:r.following_capture_sha256,
    selected_action:r.selected_next_action};
}
export async function releaseIdentity(scopePin,r){return digest(currentIdentity(scopePin,r));}
async function dossierFromVerified(scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,spec){
  await inspectReleasePolicy(policy,policyPin);
  exact(spec,['project_id','skill_name','coordinator_id','dossier_review_sha256','declared_issued_minute'],'selected release dossier declaration');
  ident(spec.project_id,'opaque project');name(spec.skill_name);ident(spec.coordinator_id,'opaque coordinator');pin(spec.dossier_review_sha256);
  time(spec.declared_issued_minute,report.declared_review_minute);
  const r=report.rows.find(x=>key(x)===key(spec));
  need(r&&r.stage===CANDIDATE&&r.selected_next_action?.action==='prepare_company_review','Select a current candidate with explicit company-review action.');
  const {event,skill}=originalAssignment(ledger,r),v=event.project_return;
  need(spec.coordinator_id!==v.custodian_id,'Use separate declared coordinator and project custodian labels.');
  const risks=riskReturns(ledger,r);
  need(risks.length===r.historical_risk_return_count,'Historical risk inventory differs.');
  const result=await seal(DOSSIER,{...currentIdentity(scopePin,r),assignment_sha256:await releaseIdentity(scopePin,r),
    portfolio_ledger_sha256:ledgerPin,portfolio_ledger_event_count:ledger.events.length,portfolio_report_sha256:reportPin,
    portfolio_review_minute:report.declared_review_minute,company_policy:copy(policy),company_policy_sha256:policyPin,
    desired_skill_sha256:skill.desired_skill_sha256,case_report_sha256:v.case_report_sha256,project_custodian_id:v.custodian_id,
    coordinator_id:spec.coordinator_id,dossier_review_sha256:spec.dossier_review_sha256,declared_issued_minute:spec.declared_issued_minute,
    case_count:skill.case_count,returned_case_count:skill.returned_case_count,case_type_counts:copy(skill.case_type_counts),
    coverage_deficits:coverageDeficits(skill.case_type_counts,policy.minimum_case_counts),
    historical_risk_return_sha256s:risks,historical_risk_return_count:risks.length,required_control_domains:DOMAINS.slice(),
    original_project_evidence_included:false,private_instruction_text_included:false,source_record_contents_included:false,
    declared_time_only:true,...flags()},'dossier_sha256');
  await inspectReleaseDossier(result,result.dossier_sha256);return result;
}
export async function makeReleaseDossier(scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,spec,confirmed){
  need(confirmed===true,'Explicit selected company review dossier required.');
  await P.verifyPortfolioReport(report,reportPin,scope,scopePin,ledger,ledgerPin);
  return dossierFromVerified(scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,spec);
}
export async function inspectReleaseDossier(v,expected){
  budget(v);await verify(v,expected,DOSSIER,'dossier_sha256');checkFlags(v);
  exact(v,['format','scope_sha256','project_id','skill_name','desired_package_sha256','project_return_sha256','implementation_review_sha256',
    'roster_sha256','following_audit_sha256','following_capture_sha256','selected_action','assignment_sha256',
    'portfolio_ledger_sha256','portfolio_ledger_event_count','portfolio_report_sha256','portfolio_review_minute',
    'company_policy','company_policy_sha256','desired_skill_sha256','case_report_sha256','project_custodian_id','coordinator_id',
    'dossier_review_sha256','declared_issued_minute','case_count','returned_case_count','case_type_counts','coverage_deficits',
    'historical_risk_return_sha256s','historical_risk_return_count','required_control_domains','original_project_evidence_included',
    'private_instruction_text_included','source_record_contents_included','declared_time_only',...FLAGS,'dossier_sha256'],'company release dossier');
  for(const k of ['scope_sha256','desired_package_sha256','project_return_sha256','implementation_review_sha256','roster_sha256',
    'following_audit_sha256','following_capture_sha256','assignment_sha256','portfolio_ledger_sha256','portfolio_report_sha256',
    'company_policy_sha256','desired_skill_sha256','case_report_sha256','dossier_review_sha256'])pin(v[k],k);
  ident(v.project_id,'opaque project');name(v.skill_name);ident(v.project_custodian_id,'opaque project custodian');ident(v.coordinator_id,'opaque coordinator');
  need(v.project_custodian_id!==v.coordinator_id,'Project custodian and coordinator label collision.');
  exact(v.selected_action,['action','owner_id','action_review_sha256','declared_due_minute'],'selected company review action');
  need(v.selected_action.action==='prepare_company_review','Dossier action differs.');
  ident(v.selected_action.owner_id,'opaque owner');pin(v.selected_action.action_review_sha256);
  if(v.selected_action.declared_due_minute!==null)time(v.selected_action.declared_due_minute);
  const identity=Object.fromEntries(['scope_sha256','project_id','skill_name','desired_package_sha256','project_return_sha256',
    'implementation_review_sha256','roster_sha256','following_audit_sha256','following_capture_sha256','selected_action'].map(k=>[k,v[k]]));
  need(await digest(identity)===v.assignment_sha256,'Exact assignment digest differs.');
  integer(v.portfolio_ledger_event_count,1,P.MAX_RETURNS,'portfolio prefix length');time(v.portfolio_review_minute);time(v.declared_issued_minute,v.portfolio_review_minute);
  await inspectReleasePolicy(v.company_policy,v.company_policy_sha256);
  integer(v.case_count,1,100,'frozen case count');need(v.returned_case_count===v.case_count,'Incomplete candidate case population.');
  const deficits=coverageDeficits(v.case_type_counts,v.company_policy.minimum_case_counts);
  need(Object.values(v.case_type_counts).reduce((a,b)=>a+b,0)===v.case_count&&v.case_type_counts.representative>=1&&equal(deficits,v.coverage_deficits),'Declared case coverage differs.');
  need(Array.isArray(v.historical_risk_return_sha256s)&&v.historical_risk_return_sha256s.length<=P.MAX_RETURNS&&
    v.historical_risk_return_count===v.historical_risk_return_sha256s.length,'Historical risk inventory differs.');
  for(const h of v.historical_risk_return_sha256s)pin(h);
  need(new Set(v.historical_risk_return_sha256s).size===v.historical_risk_return_count,'Duplicate historical risk return.');
  need(equal(v.required_control_domains,DOMAINS)&&v.original_project_evidence_included===false&&v.private_instruction_text_included===false&&
    v.source_record_contents_included===false&&v.declared_time_only===true,'Unexpected company release dossier assertions.');
  return v;
}
async function verifyOnPrefix(scope,scopePin,ledger,v,expected,cache){
  await inspectReleaseDossier(v,expected);
  need(v.scope_sha256===scopePin&&v.portfolio_ledger_event_count<=ledger.events.length,'Release dossier outside retained portfolio history.');
  const k=v.portfolio_ledger_sha256+'|'+v.portfolio_report_sha256;
  let b=cache.get(k);
  if(!b){
    const l=await P.makePortfolioLedger(scope,scopePin,ledger.events.slice(0,v.portfolio_ledger_event_count),true);
    need(l.ledger_sha256===v.portfolio_ledger_sha256,'Release dossier historical portfolio prefix differs.');
    const r=await P.makePortfolioReport(scope,scopePin,l,l.ledger_sha256,v.portfolio_review_minute,true);
    need(r.report_sha256===v.portfolio_report_sha256,'Release dossier historical report differs.');
    b={l,r};cache.set(k,b);
  }
  need(b.l.events.length===v.portfolio_ledger_event_count,'Historical prefix count differs.');
  const rebuilt=await dossierFromVerified(scopePin,b.l,b.l.ledger_sha256,b.r,b.r.report_sha256,v.company_policy,v.company_policy_sha256,
    {project_id:v.project_id,skill_name:v.skill_name,coordinator_id:v.coordinator_id,dossier_review_sha256:v.dossier_review_sha256,
      declared_issued_minute:v.declared_issued_minute});
  need(equal(v,rebuilt),'Exact release dossier differs from original portfolio history.');return v;
}
export async function verifyReleaseDossier(scope,scopePin,ledger,ledgerPin,v,expected){
  await P.inspectPortfolioLedger(scope,scopePin,ledger,ledgerPin);
  return verifyOnPrefix(scope,scopePin,ledger,v,expected,new Map());
}
function controlSpec(d,spec){
  exact(spec,['domain','reviewer_id','review_record_sha256','status','declared_review_minute','evidence_sha256s',
    'reviewed_historical_risk_return_sha256s'],'independent control review declaration');
  need(DOMAINS.includes(spec.domain)&&CONTROL_STATES.includes(spec.status),'Unknown control review domain or status.');
  ident(spec.reviewer_id,'opaque control reviewer');pin(spec.review_record_sha256,'independent control review record');
  need(![d.project_custodian_id,d.coordinator_id,d.selected_action.owner_id].includes(spec.reviewer_id),'Use a separate declared control reviewer label.');
  time(spec.declared_review_minute,d.declared_issued_minute);
  pins(spec.evidence_sha256s,spec.status==='satisfied_declared'?1:0);
  need(Array.isArray(spec.reviewed_historical_risk_return_sha256s),'Invalid historical risk review inventory.');
  const expected=spec.domain==='historical_risk_disposition'&&spec.status==='satisfied_declared'?d.historical_risk_return_sha256s:[];
  need(equal(spec.reviewed_historical_risk_return_sha256s,expected),'Satisfied historical risk review must cover every exact retained adverse return.');
  return copy(spec);
}
export async function makeControlReview(d,dPin,spec,confirmed){
  need(confirmed===true,'Explicit independent control review declaration required.');
  await inspectReleaseDossier(d,dPin);
  return seal(CONTROL,{dossier_sha256:dPin,assignment_sha256:d.assignment_sha256,company_policy_sha256:d.company_policy_sha256,
    ...controlSpec(d,spec),declared_review_only:true,original_review_evidence_included:false,...flags()},'control_sha256');
}
export async function inspectControlReview(d,dPin,v,expected){
  budget(v);await verify(v,expected,CONTROL,'control_sha256');
  const spec=Object.fromEntries(['domain','reviewer_id','review_record_sha256','status','declared_review_minute','evidence_sha256s',
    'reviewed_historical_risk_return_sha256s'].map(k=>[k,v[k]]));
  need(equal(v,await makeControlReview(d,dPin,spec,true)),'Exact control review differs from selected dossier.');
  return v;
}
/* Latest control for each domain is selected explicitly by the reviewer.
 * The bundle preserves every supplied original control document and
 * its independent pin, including blocked or unresolved reviews. */
async function checkedControls(d,dPin,controls){
  need(Array.isArray(controls)&&controls.length<=DOMAINS.length,'Invalid selected control review population.');
  const by=new Map();
  for(const c of controls){
    exact(c,['control','control_sha256'],'original independent control review');
    await inspectControlReview(d,dPin,c.control,c.control_sha256);
    need(!by.has(c.control.domain),'Duplicate selected control review domain.');
    by.set(c.control.domain,c.control);
  }
  return by;
}
function controlSummary(d,by,minute){
  const rows=DOMAINS.map(domain=>{
    const c=by.get(domain);if(!c)return {domain,status:'not_supplied',control_sha256:null,reviewer_id:null,declared_review_minute:null,
      within_declared_age_limit:false,evidence_reference_count:0};
    need(c.declared_review_minute<=minute,'Company decision precedes a selected control review.');
    return {domain,status:c.status,control_sha256:c.control_sha256,reviewer_id:c.reviewer_id,declared_review_minute:c.declared_review_minute,
      within_declared_age_limit:minute-c.declared_review_minute<=d.company_policy.maximum_control_age_minutes,
      evidence_reference_count:c.evidence_sha256s.length};
  });
  const distinct=new Set(rows.filter(r=>r.status==='satisfied_declared'&&r.within_declared_age_limit).map(r=>r.reviewer_id)).size;
  const blockers=[];
  if(d.coverage_deficits.length)blockers.push('declared_case_coverage_insufficient');
  if(rows.some(r=>r.status==='not_supplied'))blockers.push('missing_control_reviews');
  if(rows.some(r=>r.status==='blocked_declared'))blockers.push('blocked_control_reviews');
  if(rows.some(r=>r.status==='unresolved'))blockers.push('unresolved_control_reviews');
  if(rows.some(r=>r.status!=='not_supplied'&&!r.within_declared_age_limit))blockers.push('control_review_age_exceeded');
  if(distinct<d.company_policy.minimum_distinct_control_reviewers)blockers.push('insufficient_distinct_control_reviewer_labels');
  return {rows,distinct_satisfied_control_reviewer_count:distinct,release_record_blockers:blockers};
}
export async function makeReleaseDecision(d,dPin,controls,spec,confirmed){
  need(confirmed===true,'Explicit external company decision record required.');
  await inspectReleaseDossier(d,dPin);
  const by=await checkedControls(d,dPin,controls);
  exact(spec,['decision','decision_maker_id','external_decision_record_sha256','declared_decision_minute','declared_valid_until_minute',
    'supersedes_decision_sha256'],'external company decision declaration');
  need(DECISIONS.includes(spec.decision),'Unknown declared company decision.');
  ident(spec.decision_maker_id,'opaque company decision maker');pin(spec.external_decision_record_sha256,'external company decision record');
  need(![d.coordinator_id,d.project_custodian_id,d.selected_action.owner_id,...[...by.values()].map(c=>c.reviewer_id)].includes(spec.decision_maker_id),
    'Use a separate declared company decision maker label.');
  time(spec.declared_decision_minute,d.declared_issued_minute);nullablePin(spec.supersedes_decision_sha256);
  const summary=controlSummary(d,by,spec.declared_decision_minute);
  if(spec.decision==='release_recorded'){
    need(summary.release_record_blockers.length===0,'External release record requires all declared review conditions.');
    time(spec.declared_valid_until_minute,spec.declared_decision_minute+1);
    need(spec.declared_valid_until_minute-spec.declared_decision_minute<=d.company_policy.maximum_release_minutes,'Declared release validity exceeds policy.');
  }else need(spec.declared_valid_until_minute===null,'Only release records have declared validity windows.');
  if(['suspend','revoke'].includes(spec.decision))pin(spec.supersedes_decision_sha256,'prior company decision to suspend or revoke');
  return seal(DECISION,{dossier_sha256:dPin,scope_sha256:d.scope_sha256,assignment_sha256:d.assignment_sha256,
    project_id:d.project_id,skill_name:d.skill_name,desired_package_sha256:d.desired_package_sha256,
    company_policy_sha256:d.company_policy_sha256,...copy(spec),...summary,
    declared_external_release_decision:spec.decision==='release_recorded',requires_external_authority_enforcement:true,
    original_decision_record_included:false,declared_time_only:true,...flags()},'decision_sha256');
}
export async function inspectReleaseDecision(d,dPin,controls,v,expected){
  budget(v);await verify(v,expected,DECISION,'decision_sha256');
  const spec=Object.fromEntries(['decision','decision_maker_id','external_decision_record_sha256','declared_decision_minute',
    'declared_valid_until_minute','supersedes_decision_sha256'].map(k=>[k,v[k]]));
  need(equal(v,await makeReleaseDecision(d,dPin,controls,spec,true)),'Exact external company decision differs from retained control evidence.');
  return v;
}
export async function makeReleaseReturn(d,dPin,controls,decision,decisionPin,confirmed){
  need(confirmed===true,'Explicit retention of complete original company decision artifacts required.');
  await inspectReleaseDecision(d,dPin,controls,decision,decisionPin);
  const result=await seal(BUNDLE,{dossier:copy(d),dossier_sha256:dPin,controls:sort(copy(controls),c=>c.control.domain),
    decision:copy(decision),decision_sha256:decisionPin,scope_sha256:d.scope_sha256,assignment_sha256:d.assignment_sha256,
    project_id:d.project_id,skill_name:d.skill_name,original_private_review_evidence_included:false,...flags()},'return_sha256');
  budget(result);return result;
}
export async function inspectReleaseReturn(v,expected){
  budget(v);await verify(v,expected,BUNDLE,'return_sha256');
  need(equal(v,await makeReleaseReturn(v.dossier,v.dossier_sha256,v.controls,v.decision,v.decision_sha256,true)),
    'Exact company review return differs.');return v;
}
async function validatePolicyVersions(versions,policyPin,eventCount){
  need(Array.isArray(versions)&&versions.length>0&&versions.length<=50,'Invalid bounded policy version history.');
  const seen=new Set();let previous=0;
  for(const [i,v] of versions.entries()){
    exact(v,['policy','policy_sha256','first_event_index'],'retained policy version');
    await inspectReleasePolicy(v.policy,v.policy_sha256);
    integer(v.first_event_index,i===0?0:previous,i===0?0:eventCount,'policy activation history index');
    need(!seen.has(v.policy_sha256),'A retired exact policy cannot be reactivated; review a new version.');
    seen.add(v.policy_sha256);previous=v.first_event_index;
  }
  need(versions.at(-1).policy_sha256===policyPin,'Current company policy differs from retained policy version history.');
}
async function replay(scope,scopePin,ledger,events,versions){
  need(Array.isArray(events)&&events.length<=MAX_HISTORY,'Invalid bounded company review history.');
  const latest=new Map(),history=new Map(),seen=new Set(),decisions=new Set(),cache=new Map(),dossiers=new Map();
  for(const [i,e] of events.entries()){
    exact(e,['returned','return_sha256','declared_received_minute'],'retained company decision return');
    const v=await inspectReleaseReturn(e.returned,e.return_sha256),d=v.dossier,decision=v.decision;
    const active=versions.filter(p=>p.first_event_index<=i).at(-1);
    if(decision.decision==='release_recorded')need(d.company_policy_sha256===active.policy_sha256,'Release decision uses a retired or unrelated policy.');
    if(dossiers.has(v.dossier_sha256))need(equal(dossiers.get(v.dossier_sha256),d),'Repeated dossier differs.');
    else{await verifyOnPrefix(scope,scopePin,ledger,d,v.dossier_sha256,cache);dossiers.set(v.dossier_sha256,d);}
    need(!seen.has(e.return_sha256)&&!decisions.has(v.decision_sha256),'Duplicate retained company decision.');seen.add(e.return_sha256);decisions.add(v.decision_sha256);
    time(e.declared_received_minute,decision.declared_decision_minute);
    const k=key(v),prior=latest.get(k),prev=prior?.returned.decision;
    need(decision.supersedes_decision_sha256===(prior?.returned.decision_sha256??null),'Stale or unrelated company decision supersession.');
    if(prior)need(e.declared_received_minute>prior.declared_received_minute&&decision.declared_decision_minute>=prev.declared_decision_minute,
      'Superseding company decision declares older time.');
    if(['suspend','revoke'].includes(decision.decision))need(prev&&['release_recorded','suspend'].includes(prev.decision)&&
      prior.returned.assignment_sha256===v.assignment_sha256,'Suspension or revocation must refer to the same previous release assignment.');
    // A later-arriving decision on an older project review must not replace
    // an already retained newer assignment decision.
    if(prior)need(d.portfolio_ledger_event_count>=prior.returned.dossier.portfolio_ledger_event_count,
      'Superseding company decision uses an older portfolio history prefix.');
    latest.set(k,e);if(!history.has(k))history.set(k,[]);history.get(k).push(e);
  }
  return {latest,history};
}
async function historyDocument(scopePin,policyPin,events,state,versions){
  const result=await seal(HISTORY,{scope_sha256:scopePin,active_company_policy_sha256:policyPin,retained_decision_count:events.length,
    distinct_decided_assignment_count:state.latest.size,policy_versions:copy(versions),events:copy(events),contains_sensitive_opaque_references:true,
    original_private_review_evidence_included:false,declared_time_only:true,...flags()},'history_sha256');
  budget(result);return result;
}
export async function makeReleaseHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,events,confirmed,versions=[{policy,policy_sha256:policyPin,first_event_index:0}]){
  need(confirmed===true,'Explicit company decision history retention required.');
  await P.inspectPortfolioLedger(scope,scopePin,ledger,ledgerPin);await inspectReleasePolicy(policy,policyPin);budget(events);
  await validatePolicyVersions(versions,policyPin,events.length);
  return historyDocument(scopePin,policyPin,events,await replay(scope,scopePin,ledger,events,versions),versions);
}
async function checkedHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin){
  await P.inspectPortfolioLedger(scope,scopePin,ledger,ledgerPin);await inspectReleasePolicy(policy,policyPin);
  budget(h);await verify(h,hPin,HISTORY,'history_sha256');
  await validatePolicyVersions(h.policy_versions,policyPin,h.events.length);
  const state=await replay(scope,scopePin,ledger,h.events,h.policy_versions);
  need(equal(h,await historyDocument(scopePin,policyPin,h.events,state,h.policy_versions)),'Exact company decision history differs.');return state;
}
export async function inspectReleaseHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin){
  await checkedHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin);return h;
}
export async function appendReleaseReturn(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin,event,confirmed){
  need(confirmed===true,'Explicit company decision retention and supersession required.');
  await checkedHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin);
  need(h.events.length<MAX_HISTORY,'Company decision history is full; retain it and review a new campaign.');
  // A stale policy may be retained historically in a prior history, but a
  // new release cannot be entered under a non-current declared policy.
  if(event.returned?.decision?.decision==='release_recorded')need(event.returned.dossier.company_policy_sha256===policyPin,
    'New release record must use current declared company policy.');
  return makeReleaseHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,[...h.events,copy(event)],true,h.policy_versions);
}
export async function rebindReleaseHistory(scope,scopePin,ledger,ledgerPin,oldPolicy,oldPolicyPin,h,hPin,newPolicy,newPolicyPin,confirmed){
  need(confirmed===true,'Explicit reviewed company policy change required.');
  await checkedHistory(scope,scopePin,ledger,ledgerPin,oldPolicy,oldPolicyPin,h,hPin);
  await inspectReleasePolicy(newPolicy,newPolicyPin);
  need(oldPolicyPin!==newPolicyPin,'Select a different exact reviewed policy.');
  return makeReleaseHistory(scope,scopePin,ledger,ledgerPin,newPolicy,newPolicyPin,h.events,true,[...h.policy_versions,
    {policy:newPolicy,policy_sha256:newPolicyPin,first_event_index:h.events.length}]);
}
export async function makeReleaseStatus(scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,h,hPin,confirmed){
  need(confirmed===true,'Explicit complete company release status reconciliation required.');
  await P.verifyPortfolioReport(report,reportPin,scope,scopePin,ledger,ledgerPin);
  const {latest,history}=await checkedHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,h,hPin);
  const at=report.declared_review_minute;
  need(h.events.every(e=>e.declared_received_minute<=at),'Portfolio review minute precedes a retained company decision.');
  const rows=[];
  for(const r of report.rows){
    const prior=latest.get(key(r)),decision=prior?.returned.decision??null,d=prior?.returned.dossier??null;
    const candidate=r.stage===CANDIDATE,selected=candidate&&r.selected_next_action?.action==='prepare_company_review';
    const id=selected?await releaseIdentity(scopePin,r):null;
    const matches=!!d&&d.assignment_sha256===id&&d.company_policy_sha256===policyPin;
    let state=!candidate?CURRENT_STATES[0]:!selected?CURRENT_STATES[1]:CURRENT_STATES[2];
    if(d){
      if(!matches)state='prior_decision_stale';
      else if(decision.decision==='release_recorded')state=at<decision.declared_valid_until_minute?'declared_release_current':'declared_release_expired';
      else state={defer:'declared_deferred',reject:'declared_rejected',suspend:'declared_suspended',revoke:'declared_revoked'}[decision.decision];
    }
    rows.push({project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,implementation_stage:r.stage,
      current_assignment_sha256:id,latest_decision_sha256:prior?.returned.decision_sha256??null,latest_decision_assignment_sha256:d?.assignment_sha256??null,
      latest_decision_policy_sha256:d?.company_policy_sha256??null,latest_external_decision:decision?.decision??null,
      declared_valid_until_minute:decision?.declared_valid_until_minute??null,retained_decision_count:history.get(key(r))?.length??0,
      release_state:state,current_review_matches_declared_decision:matches,execution_authorized:false,production_approval_granted:false});
  }
  const result=await seal(REPORT,{scope_sha256:scopePin,portfolio_ledger_sha256:ledgerPin,portfolio_report_sha256:reportPin,
    active_company_policy_sha256:policyPin,release_history_sha256:hPin,declared_review_minute:at,assignment_count:rows.length,
    release_state_counts:Object.fromEntries(CURRENT_STATES.map(s=>[s,rows.filter(r=>r.release_state===s).length])),
    rows,external_enforcement_required:true,declared_time_only:true,...flags()},'report_sha256');
  budget(result);return result;
}
export async function verifyReleaseStatus(v,expected,scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,h,hPin){
  budget(v);await verify(v,expected,REPORT,'report_sha256');
  need(equal(v,await makeReleaseStatus(scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,h,hPin,true)),
    'Company release status differs from retained evidence.');return v;
}
