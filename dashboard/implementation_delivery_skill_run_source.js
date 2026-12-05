/* Exact selected runtime/source evidence cohort. The original source checker
 * owns provider access. This module cannot establish attribution or causality.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectProjectExport,inspectBaseline,sourceInstant} from './implementation_delivery_source_inspection.js';
import {inspectRuntimeSnapshot} from './implementation_delivery_skill_runtime_link.js';

export const COHORT='openworkgraph.native-target-run-source-cohort.v1';
export const EVIDENCE='openworkgraph.native-target-run-source-evidence.v1';
export const REPORT='openworkgraph.native-target-run-source-review.v1';
export const MAX_CASES=25,MAX_FILE=65536;
const enc=new TextEncoder(),dec=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const OPS=Object.freeze({
 github_pr_merged:['github_pull_request','merged'],
 stripe_invoice_paid:['stripe_invoice','paid'],
 stripe_refund_processor_succeeded:['stripe_refund','succeeded'],
 jira_issue_resolved:['jira_issue','done']
});
export const OPERATIONS=Object.freeze(Object.keys(OPS));
export const STATES=Object.freeze(['missing_evidence','local_reference_needs_review','operation_not_established','missing_run_finish',
 'post_state_outside_review_window','baseline_missing','baseline_unavailable','baseline_not_before_run','baseline_too_old',
 'baseline_already_expected','reported_transition_brackets_run']);
const FLAGS=['source_read_performed','provider_contacted','runtime_contacted','execution_authorized','deployment_verified',
 'source_authenticity_verified','independent_reviewer_verified','actual_run_case_identity_verified','actual_chronology_verified',
 'business_outcome_verified','agent_causation_verified','representativeness_verified','external_sharing_authorized'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const copy=x=>JSON.parse(canonical(x));
const sort=(rows,key)=>rows.slice().sort((a,b)=>a[key]<b[key]?-1:a[key]>b[key]?1:0);
const resource=v=>need(typeof v==='string'&&/^owg:r:[a-f0-9]{32}$/.test(v),'Exact observed source reference required.');
const terminal=v=>need(typeof v==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(v),'Invalid terminal activity reference.');
const ns=m=>BigInt(m)*60000000000n;
function sameTime(a,b){return a===null||b===null?a===b:sourceInstant(a)===sourceInstant(b);}
function budget(s){need(typeof s==='string'&&enc.encode(s).length>=1&&enc.encode(s).length<=MAX_FILE,'Original source document exceeds budget.');}
async function rawPin(s){budget(s);const v=await crypto.subtle.digest('SHA-256',enc.encode(s));return Array.from(new Uint8Array(v),x=>x.toString(16).padStart(2,'0')).join('');}
function parse(s){budget(s);return parseStrictJson(s);}
export async function readOriginalSourceFile(file){
 need(file&&Number.isSafeInteger(file.size)&&file.size>=1&&file.size<=MAX_FILE&&typeof file.arrayBuffer==='function','Select a bounded original source file.');
 const raw=new Uint8Array(await file.arrayBuffer());need(raw.length===file.size,'Original file changed.');
 const s=dec.decode(raw),roundtrip=enc.encode(s);
 need(raw.length===roundtrip.length&&raw.every((x,i)=>x===roundtrip[i]),'Original bytes do not round-trip as UTF-8.');
 return s;
}
export function eligibleRuns(s){return s.rows.filter(r=>r.reported_spec_sha256===s.expected_reported_spec_sha256);}
function caseSpec(c,eligible){
 exact(c,['case_id','run_sha256','resource_ref','terminal_activity_id','expected_operation'],'selected runtime source case');
 ident(c.case_id,'case ID');pin(c.run_sha256);resource(c.resource_ref);terminal(c.terminal_activity_id);
 need(OPERATIONS.includes(c.expected_operation),'Unsupported source operation.');
 need(eligible.has(c.run_sha256),'Run is not in the exact expected-spec retained population.');
 return copy(c);
}
export async function freezeRunSourceCohort(m,mPin,s,sPin,spec,confirmed){
 need(confirmed===true,'Explicit selected-run source review confirmation required.');
 await inspectRuntimeSnapshot(m,mPin,s,sPin);
 exact(spec,['reviewer_id','review_record_sha256','source_project_id','idea_id','idea_revision','process_reference_sha256',
  'maximum_baseline_age_minutes','maximum_post_delay_minutes','cases'],'selected-run source review declaration');
 for(const k of ['reviewer_id','source_project_id','idea_id'])ident(spec[k],k);
 pin(spec.review_record_sha256);pin(spec.process_reference_sha256);integer(spec.idea_revision,1,Number.MAX_SAFE_INTEGER,'idea revision');
 for(const k of ['maximum_baseline_age_minutes','maximum_post_delay_minutes'])integer(spec[k],1,10080,k);
 const eligible=index(eligibleRuns(s),r=>r.reference.run_sha256,'eligible run digest');
 need(Array.isArray(spec.cases)&&spec.cases.length>=1&&spec.cases.length<=MAX_CASES,'Select between one and 25 exact retained runs.');
 const cases=spec.cases.map(c=>caseSpec(c,eligible));
 index(cases,c=>c.case_id,'case ID');index(cases,c=>c.run_sha256,'selected run');
 // Deliberately stronger than record/operation uniqueness: avoid multiplying
 // one source record into several apparent outcomes within this cohort.
 index(cases,c=>c.resource_ref,'selected source record');
 return seal(COHORT,{...copy(spec),cases:sort(cases,'case_id'),mapping_sha256:mPin,snapshot_sha256:sPin,
  request_sha256:s.request_sha256,population_sha256:s.population_sha256,retained_run_count:s.retained_run_count,
  eligible_run_count:eligible.size,selected_case_count:cases.length,unselected_eligible_run_count:eligible.size-cases.length,
  other_or_unknown_spec_run_count:s.retained_run_count-eligible.size,selection_basis:'explicit_reviewer_selected_nonrepresentative_cohort',
  includes_sensitive_source_references:true,...flags()},'cohort_sha256');
}
export async function inspectRunSourceCohort(m,mPin,s,sPin,c,cPin){
 await verify(c,cPin,COHORT,'cohort_sha256');
 const spec=Object.fromEntries(['reviewer_id','review_record_sha256','source_project_id','idea_id','idea_revision','process_reference_sha256',
  'maximum_baseline_age_minutes','maximum_post_delay_minutes','cases'].map(k=>[k,c[k]]));
 need(equal(c,await freezeRunSourceCohort(m,mPin,s,sPin,spec,true)),'Original selected-run source cohort differs.');
 return c;
}
async function bindOriginal(c,row,run,original,originalPin){
 pin(originalPin);need(await rawPin(original)===originalPin,'Original source-check bytes differ from independent pin.');
 const d=inspectProjectExport(parse(original)),r=d.run_reference;
 need(d.project_id===c.source_project_id&&d.idea_id===c.idea_id&&d.idea_revision_at_check===c.idea_revision&&
  await digest(d.process_reference)===c.process_reference_sha256,'Source export project or process lineage differs.');
 need(d.spec_sha256===run.reported_spec_sha256&&d.terminal_activity_id===row.terminal_activity_id&&
  d.receipt.resource_ref===row.resource_ref&&d.receipt.expected_operation===row.expected_operation,'Source export case or expected operation differs.');
 need(r&&r.deployment_id===run.reference.deployment_id&&r.run_id===run.run_id&&r.run_status===run.status&&
  sameTime(r.run_started_at,run.started_at)&&sameTime(r.run_finished_at,run.finished_at),'Source export does not identify this exact reported run metadata.');
 return d;
}
function reviewProjection(v,d,originalPin){
 const no=['source_read_performed','current_source_state_verified','receipt_body_persisted','receipt_body_returned','review_persisted',
  'agent_caused_operation_verified','business_objective_verified','reported_run_case_identity_verified','artifact_execution_verified','execution_authorized'];
 exact(v,['format','project_id','export_id','document_sha256','exported_at','idea_revision_at_export','current_idea_revision',
  'idea_revision_matches_export','exact_retained_export_bytes_match','process_expectation_status','run_attribution_status',
  'current_process_reference_status','process_reference_is_current','latest_process_revision','historical_source_operation_reported_verified',
  'historical_source_availability','historical_source_checked_at',...no],'existing local source review');
 need(v.format==='openworkgraph.project-source-check-review.v1'&&v.project_id===d.project_id&&
  v.export_id==='source_export_'+originalPin&&v.document_sha256===originalPin&&v.exact_retained_export_bytes_match===true&&
  v.idea_revision_at_export===d.idea_revision_at_check&&sameTime(v.exported_at,d.checked_at)&&no.every(k=>v[k]===false),
  'Existing local source review does not match original bytes or authority boundaries.');
 integer(v.current_idea_revision,1,Number.MAX_SAFE_INTEGER,'current idea revision');
 need(v.idea_revision_matches_export===(v.current_idea_revision===v.idea_revision_at_export)&&
  typeof v.process_reference_is_current==='boolean'&&typeof v.current_process_reference_status==='string'&&
  v.current_process_reference_status.length<=96,'Invalid local process review status.');
 if(v.latest_process_revision!==null)integer(v.latest_process_revision,1,Number.MAX_SAFE_INTEGER,'latest process revision');
 need(['retained_expectation_matches','retained_expectation_unavailable_or_changed'].includes(v.process_expectation_status)&&
  ['retained_run_snapshot_matches','retained_run_snapshot_changed','run_attribution_unavailable_or_changed'].includes(v.run_attribution_status),
  'Invalid local source association review.');
 need(v.historical_source_operation_reported_verified===d.receipt.operation_verified&&
  v.historical_source_availability===d.receipt.availability&&sameTime(v.historical_source_checked_at,d.receipt.verified_at??null),
  'Local historical source review differs from original receipt.');
 return copy(v);
}
export function classifyRunSource(c,run,d,baseline,review){
 if(!review.idea_revision_matches_export||!review.process_reference_is_current||
  review.process_expectation_status!=='retained_expectation_matches'||review.run_attribution_status!=='retained_run_snapshot_matches')
  return 'local_reference_needs_review';
 if(!d.receipt.operation_verified)return 'operation_not_established';
 if(run.finished_at===null)return 'missing_run_finish';
 const start=sourceInstant(run.started_at),finish=sourceInstant(run.finished_at),post=sourceInstant(d.receipt.verified_at);
 if(post<finish||post>finish+ns(c.maximum_post_delay_minutes))return 'post_state_outside_review_window';
 if(!baseline)return 'baseline_missing';
 if(!baseline.source_state_verified)return 'baseline_unavailable';
 const before=sourceInstant(baseline.verified_at);
 if(before>=start)return 'baseline_not_before_run';
 if(before<start-ns(c.maximum_baseline_age_minutes))return 'baseline_too_old';
 if(baseline.provider_reported_state===OPS[d.receipt.expected_operation][1])return 'baseline_already_expected';
 return 'reported_transition_brackets_run';
}
async function reconstruct(m,mPin,s,sPin,c,cPin,spec){
 await inspectRunSourceCohort(m,mPin,s,sPin,c,cPin);
 exact(spec,['case_id','source_json','source_sha256','baseline_json','baseline_sha256','local_review'],'private selected source evidence');
 const row=c.cases.find(x=>x.case_id===spec.case_id);need(row,'Unknown selected source case.');
 const run=s.rows.find(r=>r.reference.run_sha256===row.run_sha256);
 const d=await bindOriginal(c,row,run,spec.source_json,spec.source_sha256);
 let baseline=null;
 if(spec.baseline_json===null)need(spec.baseline_sha256===null,'Missing original baseline bytes.');
 else{
  pin(spec.baseline_sha256);need(await rawPin(spec.baseline_json)===spec.baseline_sha256,'Original baseline bytes differ from independent pin.');
  baseline=inspectBaseline(parse(spec.baseline_json));
  need(baseline.resource_ref===row.resource_ref&&baseline.source_type===OPS[row.expected_operation][0],'Baseline source identity differs.');
 }
 const review=reviewProjection(spec.local_review,d,spec.source_sha256);
 return seal(EVIDENCE,{...copy(spec),cohort_sha256:cPin,run_sha256:row.run_sha256,
  state:classifyRunSource(c,run,d,baseline,review),reported_run_status:run.status,
  reported_run_outcome_flag:run.outcome_reported_verified,historical_expected_operation_reported:d.receipt.operation_verified,
  includes_private_original_source_documents:true,local_review_response_authenticated_independently:false,
  exact_current_run_detail_verified_independently:false,...flags()},'evidence_sha256');
}
export async function collectRunSourceEvidence(m,mPin,s,sPin,c,cPin,spec,reviewLocal,readRun,confirmed){
 need(confirmed===true&&typeof reviewLocal==='function'&&typeof readRun==='function','Explicit local source and retained-run review required.');
 await inspectRunSourceCohort(m,mPin,s,sPin,c,cPin);
 exact(spec,['case_id','source_json','source_sha256','baseline_json','baseline_sha256'],'original selected source files');
 const row=c.cases.find(x=>x.case_id===spec.case_id);need(row,'Unknown selected source case.');
 const run=s.rows.find(r=>r.reference.run_sha256===row.run_sha256);
 await bindOriginal(c,row,run,spec.source_json,spec.source_sha256);
 // Reject malformed optional baseline before sending original bytes to the
 // existing local review endpoint, even though no provider read occurs.
 if(spec.baseline_json!==null){
  pin(spec.baseline_sha256);need(await rawPin(spec.baseline_json)===spec.baseline_sha256,'Baseline pin differs.');
  const b=inspectBaseline(parse(spec.baseline_json));
  need(b.resource_ref===row.resource_ref&&b.source_type===OPS[row.expected_operation][0],'Baseline source identity differs.');
 }else need(spec.baseline_sha256===null,'Missing original baseline.');
 // The injected reader is the existing exact-pinned local run detail reader.
 // It refuses changed run metadata or step inventory, not merely a run ID.
 await readRun(run);
 const local_review=await reviewLocal(c.idea_id,c.source_project_id,spec.source_json);
 await readRun(run);
 return reconstruct(m,mPin,s,sPin,c,cPin,{...spec,local_review});
}
export async function inspectRunSourceEvidence(m,mPin,s,sPin,c,cPin,e,ePin){
 await verify(e,ePin,EVIDENCE,'evidence_sha256');
 const spec=Object.fromEntries(['case_id','source_json','source_sha256','baseline_json','baseline_sha256','local_review'].map(k=>[k,e[k]]));
 need(equal(e,await reconstruct(m,mPin,s,sPin,c,cPin,spec)),'Original selected source evidence differs.');
 return e;
}
export async function makeRunSourceReport(m,mPin,s,sPin,c,cPin,evidence,confirmed){
 need(confirmed===true,'Explicit complete selected case review required.');
 await inspectRunSourceCohort(m,mPin,s,sPin,c,cPin);
 need(Array.isArray(evidence)&&evidence.length<=c.cases.length,'Invalid selected case evidence inventory.');
 const by=new Map();
 for(const x of evidence){
  exact(x,['evidence','evidence_sha256'],'independent selected evidence pin');
  await inspectRunSourceEvidence(m,mPin,s,sPin,c,cPin,x.evidence,x.evidence_sha256);
  need(!by.has(x.evidence.case_id),'Duplicate selected source case evidence.');by.set(x.evidence.case_id,x.evidence);
 }
 const rows=c.cases.map(row=>{
  const run=s.rows.find(r=>r.reference.run_sha256===row.run_sha256),e=by.get(row.case_id);
  return {case_id:row.case_id,run_sha256:row.run_sha256,evidence_sha256:e?.evidence_sha256??null,
   state:e?.state??'missing_evidence',reported_run_status:run.status,reported_run_outcome_flag:run.outcome_reported_verified,
   historical_expected_operation_reported:e?.historical_expected_operation_reported??null};
 });
 const counts=Object.fromEntries(STATES.map(k=>[k,rows.filter(r=>r.state===k).length]));
 return seal(REPORT,{mapping_sha256:mPin,snapshot_sha256:sPin,cohort_sha256:cPin,population_sha256:s.population_sha256,
  retained_run_count:c.retained_run_count,eligible_run_count:c.eligible_run_count,selected_case_count:c.selected_case_count,
  unselected_eligible_run_count:c.unselected_eligible_run_count,other_or_unknown_spec_run_count:c.other_or_unknown_spec_run_count,
  evidence_count:by.size,state_counts:counts,rows,reported_transition_count:counts.reported_transition_brackets_run,
  source_evidence_population_complete:by.size===rows.length,includes_original_source_documents:false,
  includes_original_run_identifiers:false,includes_original_source_references:false,includes_raw_timestamps:false,
  current_source_state_verified:false,selected_cases_not_population_estimate:true,...flags()},'report_sha256');
}
export async function verifyRunSourceReport(m,mPin,s,sPin,c,cPin,evidence,v,expected){
 await verify(v,expected,REPORT,'report_sha256');
 need(equal(v,await makeRunSourceReport(m,mPin,s,sPin,c,cPin,evidence,true)),'Selected source report differs from original evidence.');return v;
}

/* Minimized companion for the existing external-AI proposal revision path.
 * Preserve the full selected denominator; never supply original record or
 * run identities, original bytes, or a new proposal/evidence schema. */
export const IMPROVEMENT='openworkgraph.native-target-run-source-improvement-context.v1';
export const IMPROVEMENT_FOCUS=Object.freeze(['missing_source_evidence','local_association_review',
 'source_expectation_and_baseline','reported_transition_and_outcome','held_out_case_design','other_reviewed_question']);
const MAX_CONTEXT_BYTES=256*1024;
const OUTCOME_FLAGS=['reported_true','reported_false','not_reported'];
const REPORTED_OPERATION=['reported_true','reported_false','not_reported'];
const guidance=Object.freeze([
 'Use the original reviewed implementation proposal and prepared human-work evidence in the existing evidence-linked proposal contract. This companion is not observed-event evidence.',
 'Distinguish reported run status, reported outcome flag, historical reported source operation, reported before/after transition, actual agent causation and actual business success.',
 'The selected runs were chosen explicitly, not sampled for population estimation. Do not extrapolate their results to all retained runs, all skill executions or all business cases.',
 'Investigate missing baselines, stale associations, incompatible expectations, delayed observations, repeated or unrelated human actions and alternative explanations. Request new independent evidence rather than inventing missing facts.',
 'If revising the proposal, preserve exact original packet references, policy constraints, unresolved questions and authorization requirements. Propose separate held-out source checks, escalation, rollback and independent grading for material changes.',
 'Do not change a workflow, source system or runtime. No reported transition establishes authorization, actual deployment, causal improvement or savings.'
]);
const outcomeFlag=x=>x===null?'not_reported':x?'reported_true':'reported_false';
const partition=(rows,keys,fn)=>Object.fromEntries(keys.map(k=>[k,rows.filter(x=>fn(x)===k).length]));
function contextCounts(rows){
 const state_counts=partition(rows,STATES,x=>x.state);
 const status_keys=['succeeded','failed','handed_to_human','cancelled','running'];
 const reported_status_counts=partition(rows,status_keys,x=>x.reported_run_status);
 const outcome_flag_counts=partition(rows,OUTCOME_FLAGS,x=>outcomeFlag(x.reported_run_outcome_flag));
 const historical_operation_counts=partition(rows,REPORTED_OPERATION,x=>outcomeFlag(x.historical_expected_operation_reported));
 const status_by_source_state=Object.fromEntries(status_keys.map(k=>[k,partition(rows.filter(r=>r.reported_run_status===k),STATES,x=>x.state)]));
 const outcome_flag_by_source_state=Object.fromEntries(OUTCOME_FLAGS.map(k=>[k,partition(rows.filter(r=>outcomeFlag(r.reported_run_outcome_flag)===k),STATES,x=>x.state)]));
 return {selected_case_count:rows.length,evidence_count:rows.length-state_counts.missing_evidence,
  reported_transition_count:state_counts.reported_transition_brackets_run,state_counts,reported_status_counts,outcome_flag_counts,
  historical_operation_counts,status_by_source_state,outcome_flag_by_source_state};
}
function contextBudget(v){need(enc.encode(canonical(v)).byteLength<=MAX_CONTEXT_BYTES,'Selected source improvement companion exceeds local byte budget.');}
export async function makeRunSourceImprovement(m,mPin,s,sPin,c,cPin,evidence,report,reportPin,spec,confirmed){
 need(confirmed===true,'Explicit selected source improvement context preparation required.');
 await verifyRunSourceReport(m,mPin,s,sPin,c,cPin,evidence,report,reportPin);
 exact(spec,['reviewer_id','review_record_sha256','declared_review_minute','focus'],'source improvement context review');
 ident(spec.reviewer_id,'opaque improvement reviewer label');pin(spec.review_record_sha256);
 integer(spec.declared_review_minute,m.declared_review_minute,1000000000,'declared context review minute');
 need(IMPROVEMENT_FOCUS.includes(spec.focus),'Unknown explicit source improvement focus.');
 const cases=index(c.cases,x=>x.case_id,'original selected source case');
 const rows=report.rows.map(r=>({...r,expected_operation:cases.get(r.case_id).expected_operation}));
 const operations=OPERATIONS.filter(k=>rows.some(r=>r.expected_operation===k)).map(k=>({
  expected_operation:k,...contextCounts(rows.filter(r=>r.expected_operation===k))
 }));
 const target=m.rows.find(r=>r.request_sha256===s.request_sha256);
 need(target,'Exact source review target not retained.');
 const result=await seal(IMPROVEMENT,{
  mapping_sha256:mPin,snapshot_sha256:sPin,population_sha256:s.population_sha256,cohort_sha256:cPin,source_review_sha256:reportPin,
  scope_sha256:m.scope_sha256,fleet_scope_sha256:m.fleet_scope_sha256,request_sha256:s.request_sha256,
  desired_package_sha256:target.desired_package_sha256,desired_skill_sha256:target.desired_skill_sha256,
  expected_reported_spec_sha256:target.expected_reported_spec_sha256,
  original_process_reference_sha256:c.process_reference_sha256,original_idea_revision:c.idea_revision,
  reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,declared_review_minute:spec.declared_review_minute,focus:spec.focus,
  window_from_minute:m.window_from_minute,window_before_minute:m.window_before_minute,
  maximum_baseline_age_minutes:c.maximum_baseline_age_minutes,maximum_post_delay_minutes:c.maximum_post_delay_minutes,
  retained_run_count:report.retained_run_count,eligible_run_count:report.eligible_run_count,
  unselected_eligible_run_count:report.unselected_eligible_run_count,other_or_unknown_spec_run_count:report.other_or_unknown_spec_run_count,
  selected_source_summary:contextCounts(rows),operations,
  selected_cases_not_population_estimate:true,full_selected_case_denominator_retained:true,
  source_evidence_population_complete:report.source_evidence_population_complete,
  original_case_ids_included:false,original_run_identifiers_included:false,deployment_identifiers_included:false,
  original_source_references_included:false,original_source_documents_included:false,raw_timestamps_included:false,
  original_private_proposal_included:false,observed_event_citations_included:false,
  original_human_work_evidence_and_reviewed_proposal_required:true,existing_proposal_contract_required:true,
  current_source_state_verified:false,independent_source_outcome_review_required:true,human_review_required:true,
  actual_skill_execution_verified:false,automatic_recommendation_performed:false,external_ai_invoked:false,
  company_approval_granted:false,workflow_replaced:false,savings_verified:false,declared_time_only:true,
  ...flags(),instructions:guidance.slice()
 },'feedback_sha256');
 contextBudget(result);return result;
}
export async function verifyRunSourceImprovement(m,mPin,s,sPin,c,cPin,evidence,report,reportPin,v,expected){
 contextBudget(v);await verify(v,expected,IMPROVEMENT,'feedback_sha256');
 const spec=Object.fromEntries(['reviewer_id','review_record_sha256','declared_review_minute','focus'].map(k=>[k,v[k]]));
 need(equal(v,await makeRunSourceImprovement(m,mPin,s,sPin,c,cPin,evidence,report,reportPin,spec,true)),
  'Selected source improvement context differs from original frozen case and evidence population.');
 return v;
}
