/* Fleet-level retention and reconciliation of ordered remediation returns.
 * The private library stays with the coordinator. Returns contain only the
 * already-minimized journal artifacts and independently retained pins.
 * File state, original receipt structure, and readiness to DESIGN a further
 * isolated shadow test are distinct; no authorization or execution is inferred.
 */
import {canonical,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as C from './implementation_delivery_skill_followup.js';
import * as R from './implementation_delivery_skill_remediation.js';
import * as M from './implementation_delivery_skill_mixed_review.js';

export const LEDGER='openworkgraph.native-skill-mixed-fleet-return-ledger.v1';
export const RETURN='openworkgraph.native-skill-mixed-fleet-return.v1';
export const REPORT='openworkgraph.native-skill-mixed-fleet-review.v1';
export const HANDOFF='openworkgraph.native-skill-mixed-fleet-shadow-design-handoff.v1';
const MAX_BYTES=8*1024*1024-1,MAX_RETURNS=400,MAX_MINUTE=1000000000;
const enc=new TextEncoder();
const PREVIEW=new Set(['preview_missing_install','preview_version_upgrade']);
const FLAGS=['project_identity_verified','operator_identity_verified','actual_installed_version_verified',
  'client_discovery_verified','client_permissions_verified','skill_invocation_verified','business_outcome_verified',
  'deployment_verified','execution_authorized','external_sharing_authorized','actual_remediation_execution_verified',
  'causal_improvement_verified','chronology_independently_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const key=r=>r.project_id+'|'+r.skill_name;
const clone=x=>JSON.parse(canonical(x));
const counts=(rows,field,states)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[field]===s).length]));
const PROJECT_STATES=['no_mixed_return','partial_or_missing_final_receipt','all_steps_without_final_receipt',
  'complete_receipt_no_independent_pin','complete_receipt_independent_pin_matched'];
const STEP_STATES=['not_applicable','no_mixed_return','no_exact_nested_receipt','nested_only','outer_step_receipt_recomputed'];
const AUDIT_STATES=['not_applicable','no_mixed_return','no_following_audit','same_declared_audit','different_declared_audit'];
const HANDOFF_STATES=['not_applicable','requires_mixed_return','requires_exact_outer_receipt','requires_independent_final_pin',
  'requires_fresh_exact_file_observation','requires_matching_declared_current_audit','candidate_for_separate_shadow_design'];
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Fleet remediation return exceeds the local document budget.');}
function eligibleProjects(plan){return [...new Set(plan.rows.filter(r=>PREVIEW.has(r.action)).map(r=>r.project_id))].sort();}
async function validatedBasis({library,libraryPin,baseline,baselinePin}){
  await C.inspectFollowupBaseline(baseline,baselinePin,library,libraryPin);
  const c=baseline.original_checkpoint,plan=baseline.original_plan;
  const inputs={library,libraryPin,scope:c.scope,scopePin:c.scope_sha256,ledger:c.ledger,ledgerPin:c.ledger_sha256,report:c.report,reportPin:c.report_sha256};
  const candidates=await R.makeRemediationCandidates(inputs,true);
  return {library,libraryPin,baseline,baselinePin,inputs,candidates,plan,projects:eligibleProjects(plan)};
}
async function projectInputs(basis,projectId,preparation,preparationPin){
  need(basis.projects.includes(projectId),'Mixed return is outside the original reviewed preview project population.');
  const order=await R.makeProjectRemediationOrder(basis.inputs,basis.candidates,basis.candidates.candidates_sha256,
    basis.plan,basis.baseline.plan_sha256,projectId,true);
  return {order,orderPin:order.order_sha256,coordinatorPlanPin:basis.baseline.plan_sha256,bundlePin:order.bundle_sha256,
    auditPin:order.expected_audit_sha256,preparation,preparationPin};
}
async function checkedReturn(basis,spec){
  exact(spec,['project_id','declared_received_minute','supersedes_return_sha256','review_bundle','review_bundle_sha256',
    'mixed_plan_sha256','preparation_sha256','independent_final_receipt_sha256'],'original minimized mixed return declaration');
  ident(spec.project_id,'opaque project');
  integer(spec.declared_received_minute,basis.baseline.baseline_review_minute,MAX_MINUTE,'declared receipt minute');
  if(spec.supersedes_return_sha256!==null)pin(spec.supersedes_return_sha256,'superseded return');
  pin(spec.review_bundle_sha256,'original minimized return bundle');
  pin(spec.mixed_plan_sha256,'independent mixed preview pin');
  pin(spec.preparation_sha256,'independent original preparation pin');
  if(spec.independent_final_receipt_sha256!==null)pin(spec.independent_final_receipt_sha256,'independent completion receipt pin');
  budget(spec.review_bundle);
  const original=spec.review_bundle;
  need(original.project_id===spec.project_id,'Mixed return project differs from declaration.');
  const inputs=await projectInputs(basis,spec.project_id,original.preparation,spec.preparation_sha256);
  const {review}=await M.inspectMixedReviewBundle(original,spec.review_bundle_sha256,spec.mixed_plan_sha256,inputs,spec.independent_final_receipt_sha256);
  const entry=await seal(RETURN,{baseline_sha256:basis.baselinePin,coordinator_plan_sha256:basis.baseline.plan_sha256,
    project_id:spec.project_id,declared_received_minute:spec.declared_received_minute,supersedes_return_sha256:spec.supersedes_return_sha256,
    review_bundle_sha256:spec.review_bundle_sha256,mixed_plan_sha256:spec.mixed_plan_sha256,preparation_sha256:spec.preparation_sha256,
    independent_final_receipt_sha256:spec.independent_final_receipt_sha256,review_sha256:review.review_sha256,
    original_review_bundle:clone(original),includes_private_instruction_text:false,declared_receipt_time_only:true,...flags()},'return_sha256');
  budget(entry);
  return {entry,review};
}
function returnSpec(entry){
  return {project_id:entry.project_id,declared_received_minute:entry.declared_received_minute,
    supersedes_return_sha256:entry.supersedes_return_sha256,review_bundle:entry.original_review_bundle,
    review_bundle_sha256:entry.review_bundle_sha256,mixed_plan_sha256:entry.mixed_plan_sha256,
    preparation_sha256:entry.preparation_sha256,independent_final_receipt_sha256:entry.independent_final_receipt_sha256};
}
async function checkedPopulation(basis,returns){
  need(Array.isArray(returns)&&returns.length<=MAX_RETURNS,'Invalid bounded mixed return history.');
  const latest=new Map(),bundles=new Set(),entries=new Set();
  for(const entry of returns){
    budget(entry);await verify(entry,entry.return_sha256,RETURN,'return_sha256');
    const checked=await checkedReturn(basis,returnSpec(entry));
    need(equal(entry,checked.entry),'Original exact fleet mixed return differs.');
    const prior=latest.get(entry.project_id)?.entry;
    need(entry.supersedes_return_sha256===(prior?.return_sha256??null),'Mixed return must supersede the latest retained return for its own project.');
    if(prior)need(entry.declared_received_minute>prior.declared_received_minute,'Superseding return requires a strictly later declared receipt minute.');
    need(!entries.has(entry.return_sha256),'Duplicate retained mixed return.');
    // An identical original document can gain an independently retained
    // completion pin, but cannot create another observation merely by replay.
    const reuse=bundles.has(entry.review_bundle_sha256);
    if(reuse)need(prior?.review_bundle_sha256===entry.review_bundle_sha256&&prior.independent_final_receipt_sha256===null&&
      entry.independent_final_receipt_sha256!==null&&prior.mixed_plan_sha256===entry.mixed_plan_sha256&&
      prior.preparation_sha256===entry.preparation_sha256,'Repeated mixed return is not a new receipt observation.');
    entries.add(entry.return_sha256);bundles.add(entry.review_bundle_sha256);
    latest.set(entry.project_id,checked);
  }
  return latest;
}
async function ledgerDocument(basis,returns,latest){
  const result=await seal(LEDGER,{baseline_sha256:basis.baselinePin,coordinator_plan_sha256:basis.baseline.plan_sha256,
    scope_sha256:basis.baseline.scope_sha256,library_sha256:basis.libraryPin,eligible_project_count:basis.projects.length,
    retained_return_count:returns.length,current_return_project_count:latest.size,
    returns:clone(returns),includes_private_instruction_text:false,original_private_library_included:false,
    declared_receipt_time_only:true,approval_restored:false,...flags()},'ledger_sha256');
  budget(result);return result;
}
export async function makeMixedFleetLedger(inputs,returns,confirmed){
  need(confirmed===true,'Explicit retention of minimized fleet journal returns required.');
  budget(returns);
  const basis=await validatedBasis(inputs),latest=await checkedPopulation(basis,returns);
  return ledgerDocument(basis,returns,latest);
}
async function inspectLedgerBasis(inputs,ledger,expected){
  budget(ledger);await verify(ledger,expected,LEDGER,'ledger_sha256');
  const basis=await validatedBasis(inputs),latest=await checkedPopulation(basis,ledger.returns);
  const rebuilt=await ledgerDocument(basis,ledger.returns,latest);
  need(equal(ledger,rebuilt),'Exact retained mixed fleet ledger differs from the frozen baseline.');
  return {basis,latest,ledger};
}
export async function inspectMixedFleetLedger(inputs,ledger,expected){
  await inspectLedgerBasis(inputs,ledger,expected);return ledger;
}
export async function appendMixedFleetReturn(inputs,ledger,ledgerPin,spec,confirmed){
  need(confirmed===true,'Explicit retention and supersession of the selected project return required.');
  const {basis,latest}=await inspectLedgerBasis(inputs,ledger,ledgerPin);
  need(ledger.returns.length<MAX_RETURNS,'Fleet mixed return history is full; retain it and review a new baseline.');
  const checked=await checkedReturn(basis,spec),entry=checked.entry,prior=latest.get(entry.project_id)?.entry;
  need(entry.supersedes_return_sha256===(prior?.return_sha256??null),'Selected return supersedes a stale or unrelated original.');
  if(prior)need(entry.declared_received_minute>prior.declared_received_minute,'Superseding return requires a strictly later declared receipt minute.');
  const already=ledger.returns.some(r=>r.review_bundle_sha256===entry.review_bundle_sha256);
  if(already)need(prior?.review_bundle_sha256===entry.review_bundle_sha256&&prior.independent_final_receipt_sha256===null&&
    entry.independent_final_receipt_sha256!==null&&prior.mixed_plan_sha256===entry.mixed_plan_sha256&&
    prior.preparation_sha256===entry.preparation_sha256,'Repeated mixed return is not a new receipt observation.');
  const returns=[...ledger.returns,entry];latest.set(entry.project_id,checked);
  return ledgerDocument(basis,returns,latest);
}
function projectState(review){
  if(!review)return 'no_mixed_return';
  if(review.original_final_receipt_recomputed)return review.independent_final_receipt_pin_matched?
    'complete_receipt_independent_pin_matched':'complete_receipt_no_independent_pin';
  return review.exact_original_outer_step_receipt_count===review.planned_step_count?
    'all_steps_without_final_receipt':'partial_or_missing_final_receipt';
}
function stepState(step){
  if(step.step_receipt_status==='exact')return 'outer_step_receipt_recomputed';
  if(step.operation_journal_status==='exact_retained_receipt')return 'nested_only';
  return 'no_exact_nested_receipt';
}
function handoffState(row){
  if(!PREVIEW.has(row.selected_action))return 'not_applicable';
  if(row.mixed_return_sha256===null)return 'requires_mixed_return';
  if(row.step_receipt_state!=='outer_step_receipt_recomputed')return 'requires_exact_outer_receipt';
  if(row.project_receipt_state!=='complete_receipt_independent_pin_matched')return 'requires_independent_final_pin';
  if(row.observation_state!=='new_exact_desired_file')return 'requires_fresh_exact_file_observation';
  if(row.current_audit_agreement!=='same_declared_audit')return 'requires_matching_declared_current_audit';
  return 'candidate_for_separate_shadow_design';
}
function projectSummary(id,current,historyCount){
  const entry=current?.entry,review=current?.review;
  return {project_id:id,retained_return_count:historyCount,latest_return_sha256:entry?.return_sha256??null,
    latest_declared_received_minute:entry?.declared_received_minute??null,mixed_plan_sha256:entry?.mixed_plan_sha256??null,
    preparation_sha256:entry?.preparation_sha256??null,review_sha256:review?.review_sha256??null,
    project_receipt_state:projectState(review),original_final_receipt_sha256:review?.original_final_receipt_sha256??null,
    independent_final_receipt_pin_matched:review?.independent_final_receipt_pin_matched??false,
    declared_current_audit_sha256:review?.current_audit_sha256??null,planned_step_count:review?.planned_step_count??null,
    exact_nested_receipt_count:review?.exact_original_nested_receipt_count??null,
    exact_outer_step_receipt_count:review?.exact_original_outer_step_receipt_count??null};
}
function assignmentRow(row,current){
  const applicable=PREVIEW.has(row.selected_action),entry=applicable?current?.entry:null,review=applicable?current?.review:null;
  let step=null;
  if(review){
    step=review.steps.find(s=>s.selected_skill_names.includes(row.skill_name));
    need(step&&step.preview_sha256===row.preview_sha256,'Exact original mixed step and reviewed assignment preview differ.');
  }
  const audit=review?.current_audit_sha256??null;
  const result={project_id:row.project_id,skill_name:row.skill_name,desired_package_sha256:row.desired_package_sha256,
    selected_action:row.selected_action,decision_review_sha256:row.decision_review_sha256,
    baseline_review_state:row.baseline_review_state,observation_state:row.observation_state,task_state:row.task_state,
    preparation_state:row.preparation_state,preparation_sha256:row.preparation_sha256,
    preview_sha256:row.preview_sha256,following_capture_sha256:row.following_capture_sha256,
    following_audit_sha256:row.following_audit_sha256,following_declared_capture_minute:row.following_declared_capture_minute,
    mixed_return_sha256:entry?.return_sha256??null,mixed_plan_sha256:entry?.mixed_plan_sha256??null,mixed_review_sha256:review?.review_sha256??null,
    step_ordinal:step?.ordinal??null,operation_receipt_sha256:step?.operation_receipt_sha256??null,step_receipt_sha256:step?.step_receipt_sha256??null,
    step_receipt_state:!applicable?'not_applicable':!step?'no_mixed_return':stepState(step),
    project_receipt_state:applicable?projectState(review):'not_applicable',
    independent_final_receipt_sha256:entry?.independent_final_receipt_sha256??null,mixed_current_audit_sha256:audit,
    current_audit_agreement:!applicable?'not_applicable':!review?'no_mixed_return':!row.following_audit_sha256?'no_following_audit':
      audit===row.following_audit_sha256?'same_declared_audit':'different_declared_audit',
    actual_action_performed_verified:false,project_files_independently_read:false};
  return {...result,shadow_design_state:handoffState(result)};
}
function mergePreparations(manual,latest){
  need(Array.isArray(manual),'Invalid original preparation receipt population.');
  const by=index(manual,p=>p.project_id,'original selected preparation project');
  for(const [id,{entry}] of latest){
    const value={project_id:id,receipt:entry.original_review_bundle.preparation,receiptPin:entry.preparation_sha256};
    const supplied=by.get(id);
    if(supplied)need(equal(supplied,value),'Current mixed return and separately supplied preparation receipt differ.');
    by.set(id,value);
  }
  return [...by.values()];
}
export async function reviewMixedFleet(inputs,ledger,ledgerPin,confirmed){
  need(confirmed===true,'Explicit full frozen fleet mixed return review required.');
  const {basis,latest}=await inspectLedgerBasis(inputs,ledger,ledgerPin);
  const followupInputs={...inputs,preparations:mergePreparations(inputs.preparations??[],latest)};
  const followup=await C.reviewFollowup(followupInputs,true);
  for(const {entry} of latest.values())need(entry.declared_received_minute<=followup.following_review_minute,
    'Selected mixed return receipt minute is later than the declared following fleet review.');
  const projects=basis.projects.map(id=>projectSummary(id,latest.get(id),ledger.returns.filter(r=>r.project_id===id).length));
  const rows=followup.rows.map(row=>assignmentRow(row,latest.get(row.project_id)));
  const result=await seal(REPORT,{baseline_sha256:basis.baselinePin,coordinator_plan_sha256:basis.baseline.plan_sha256,
    mixed_ledger_sha256:ledgerPin,followup_sha256:followup.followup_sha256,following_checkpoint_sha256:followup.following_checkpoint_sha256,
    following_review_minute:followup.following_review_minute,assignment_count:rows.length,selected_decision_count:followup.selected_decision_count,
    preview_operation_count:followup.preview_operation_count,eligible_project_count:projects.length,current_return_project_count:latest.size,
    retained_return_count:ledger.returns.length,projects,rows,
    project_receipt_counts:counts(projects,'project_receipt_state',PROJECT_STATES),
    step_receipt_assignment_counts:counts(rows,'step_receipt_state',STEP_STATES),
    declared_audit_agreement_counts:counts(rows,'current_audit_agreement',AUDIT_STATES),
    shadow_design_counts:counts(rows,'shadow_design_state',HANDOFF_STATES),
    candidate_for_separate_shadow_design_count:rows.filter(r=>r.shadow_design_state==='candidate_for_separate_shadow_design').length,
    original_private_library_included:false,includes_private_instruction_text:false,declared_time_only:true,
    shadow_design_only:true,actual_shadow_test_authorized:false,...flags()},'report_sha256');
  budget(result);return {report:result,followup};
}
export async function verifyMixedFleetReport(report,expected,inputs,ledger,ledgerPin){
  budget(report);await verify(report,expected,REPORT,'report_sha256');
  const rebuilt=await reviewMixedFleet(inputs,ledger,ledgerPin,true);
  need(equal(report,rebuilt.report),'Exact retained mixed fleet review differs.');return rebuilt;
}
export async function makeShadowDesignHandoff(inputs,ledger,ledgerPin,report,reportPin,spec,confirmed){
  need(confirmed===true,'Explicit separate isolated shadow design handoff review required.');
  await verifyMixedFleetReport(report,reportPin,inputs,ledger,ledgerPin);
  exact(spec,['project_id','reviewer_id','review_record_sha256','selected_skills'],'selected shadow design handoff');
  ident(spec.project_id,'opaque project');ident(spec.reviewer_id,'opaque reviewer');pin(spec.review_record_sha256,'independent handoff review');
  need(Array.isArray(spec.selected_skills)&&spec.selected_skills.length>0&&spec.selected_skills.length<=report.preview_operation_count,'Select one or more eligible exact assignments.');
  const chosen=index(spec.selected_skills,r=>r.skill_name,'selected skill for shadow design');
  const scoped=report.rows.filter(r=>r.project_id===spec.project_id);
  for(const d of spec.selected_skills){
    exact(d,['skill_name','desired_package_sha256','case_selection_review_sha256'],'selected exact shadow design assignment');
    pin(d.desired_package_sha256);pin(d.case_selection_review_sha256,'independent case selection review');
    const row=scoped.find(r=>r.skill_name===d.skill_name);
    need(row&&row.desired_package_sha256===d.desired_package_sha256&&row.shadow_design_state==='candidate_for_separate_shadow_design',
      'Selected assignment is not eligible for the separate isolated shadow design review.');
  }
  const rows=scoped.filter(r=>chosen.has(r.skill_name)).map(r=>({
    project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
    case_selection_review_sha256:chosen.get(r.skill_name).case_selection_review_sha256,
    preparation_sha256:r.preparation_sha256,preview_sha256:r.preview_sha256,mixed_review_sha256:r.mixed_review_sha256,
    step_receipt_sha256:r.step_receipt_sha256,independent_final_receipt_sha256:r.independent_final_receipt_sha256,
    following_capture_sha256:r.following_capture_sha256,following_audit_sha256:r.following_audit_sha256,
    required_separate_reviews:['fresh_exact_local_setup_review','independent_case_and_task_selection','company_policy_and_tool_scope',
      'isolated_native_client_observation','independent_output_and_source_outcome_review'],
    invocation_required_but_not_established:true
  }));
  const result=await seal(HANDOFF,{mixed_fleet_report_sha256:reportPin,baseline_sha256:report.baseline_sha256,
    mixed_ledger_sha256:ledgerPin,following_checkpoint_sha256:report.following_checkpoint_sha256,project_id:spec.project_id,
    reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,selected_skill_count:rows.length,rows,
    shadow_design_only:true,actual_shadow_test_authorized:false,source_case_association_verified:false,includes_private_instruction_text:false,
    original_private_library_included:false,other_project_material_included:false,...flags()},'handoff_sha256');
  budget(result);return result;
}
export async function verifyShadowDesignHandoff(handoff,expected,inputs,ledger,ledgerPin,report,reportPin){
  budget(handoff);await verify(handoff,expected,HANDOFF,'handoff_sha256');
  const spec={project_id:handoff.project_id,reviewer_id:handoff.reviewer_id,review_record_sha256:handoff.review_record_sha256,
    selected_skills:handoff.rows.map(r=>({skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,case_selection_review_sha256:r.case_selection_review_sha256}))};
  const rebuilt=await makeShadowDesignHandoff(inputs,ledger,ledgerPin,report,reportPin,spec,true);
  need(equal(handoff,rebuilt),'Exact retained separate shadow design handoff differs.');
  return rebuilt;
}
