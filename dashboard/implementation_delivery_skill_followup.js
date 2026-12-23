/* Close the remediation review loop without inferring execution or causality.
 * A baseline is the exact reviewed plan and its frozen fleet checkpoint.
 * Follow-up must be an append-only extension of that same scope and ledger.
 * File observations, returned preparation receipts, and independent human
 * dispositions remain distinct. All exports exclude private instruction text.
 */
import {canonical,exact,ident,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as F from './implementation_delivery_skill_fleet.js';
import * as R from './implementation_delivery_skill_remediation.js';

export const BASELINE='openworkgraph.native-skill-remediation-followup-baseline.v1';
export const REPORT='openworkgraph.native-skill-remediation-followup-report.v1';
export const DISPOSITIONS='openworkgraph.native-skill-remediation-followup-dispositions.v1';
const MAX_BYTES=8*1024*1024-1;
const encoder=new TextEncoder();
const key=r=>r.project_id+'|'+r.skill_name;
const clone=x=>JSON.parse(canonical(x));
const PREVIEW=new Set(['preview_missing_install','preview_version_upgrade']);
const OBSERVATION_STATES=['not_selected','deferred','no_new_capture','capture_not_strictly_after_review','project_binding_changed',
  'new_capture_stale','new_exact_desired_file','new_missing_file','new_different_file','new_unexpected_contents','new_unsafe_path','unsupported_file_audit'];
const TASK_STATES=['not_selected','deferred','await_fresh_audit','fresh_audit_returned','review_file_match_separately',
  'file_discrepancy_remains','manual_inspection_required','manual_evaluation_not_established','invocation_and_outcome_not_established'];
const FLAGS=['project_identity_verified','operator_identity_verified','actual_installed_version_verified','client_discovery_verified',
  'client_permissions_verified','skill_invocation_verified','business_outcome_verified','deployment_verified',
  'execution_authorized','external_sharing_authorized','remediation_execution_verified','causal_improvement_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const counts=(rows,field,states)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[field]===s).length]));
function budget(x){need(encoder.encode(canonical(x)).byteLength<=MAX_BYTES,'Follow-up artifact exceeds local document budget.');}
function inputBasis(library,libraryPin,checkpoint){
  return {library,libraryPin,scope:checkpoint.scope,scopePin:checkpoint.scope_sha256,ledger:checkpoint.ledger,
    ledgerPin:checkpoint.ledger_sha256,report:checkpoint.report,reportPin:checkpoint.report_sha256};
}
async function validatedPlan(library,libraryPin,checkpoint,checkpointPin,plan,planPin){
  await F.inspectFleetCheckpoint(checkpoint,checkpointPin);
  need(checkpoint.scope.library_sha256===libraryPin,'Restore the exact original private skill library.');
  const inputs=inputBasis(library,libraryPin,checkpoint),candidates=await R.makeRemediationCandidates(inputs,true);
  await R.verifyRemediationPlan(plan,planPin,inputs,candidates,candidates.candidates_sha256);
  return {inputs,candidates};
}
export async function makeFollowupBaseline(library,libraryPin,checkpoint,checkpointPin,plan,planPin,confirmed){
  need(confirmed===true,'Explicit retention of the exact reviewed remediation baseline required.');
  await validatedPlan(library,libraryPin,checkpoint,checkpointPin,plan,planPin);
  const baseline=await seal(BASELINE,{library_sha256:libraryPin,scope_sha256:checkpoint.scope_sha256,
    checkpoint_sha256:checkpointPin,plan_sha256:planPin,baseline_review_minute:checkpoint.report.declared_review_minute,
    original_checkpoint:clone(checkpoint),original_plan:clone(plan),assignment_count:plan.assignment_count,
    selected_decision_count:plan.selected_decision_count,includes_private_instruction_text:false,
    original_private_library_included:false,approval_restored:false,...flags()},'baseline_sha256');
  budget(baseline);return baseline;
}
export async function inspectFollowupBaseline(baseline,expected,library,libraryPin){
  budget(baseline);await verify(baseline,expected,BASELINE,'baseline_sha256');
  const rebuilt=await makeFollowupBaseline(library,libraryPin,baseline.original_checkpoint,baseline.checkpoint_sha256,
    baseline.original_plan,baseline.plan_sha256,true);
  need(equal(rebuilt,baseline),'Exact reviewed follow-up baseline differs.');
  return baseline;
}
function latest(ledger){
  const map=new Map();
  for(const entry of ledger.returns)map.set(entry.project_id,entry);
  return map;
}
function appendOnly(before,after){
  need(after.returns.length>=before.returns.length,'Following ledger is shorter than the reviewed baseline.');
  for(let i=0;i<before.returns.length;i++)need(equal(before.returns[i],after.returns[i]),'Following ledger rewrites the reviewed return history.');
}
function observation(d,old,newReturn,followingRow,baselineMinute,reviewMinute,maxAge){
  if(d.action==='not_selected')return 'not_selected';
  if(d.action==='defer')return 'deferred';
  if(!newReturn||newReturn.return_sha256===old?.return_sha256)return 'no_new_capture';
  const capture=newReturn.capture;
  // Same-minute captures cannot establish strict ordering after review.
  if(capture.declared_capture_minute<=baselineMinute)return 'capture_not_strictly_after_review';
  // A new local directory binding is not evidence that the earlier project
  // was remediated. For unsupported manual clients both bindings are null.
  if(old&&old.capture.audit.project_binding_sha256!==capture.audit.project_binding_sha256)return 'project_binding_changed';
  if(reviewMinute-capture.declared_capture_minute>maxAge)return 'new_capture_stale';
  switch(followingRow.declared_audit_state){
    case 'exact_desired_skill_bytes_present':return 'new_exact_desired_file';
    case 'missing_skill':return 'new_missing_file';
    case 'different_skill_bytes':return 'new_different_file';
    case 'unexpected_skill_directory_contents':return 'new_unexpected_contents';
    case 'unsafe_or_unreadable_skill_path':return 'new_unsafe_path';
    case 'client_not_supported':return 'unsupported_file_audit';
    default:throw Error('Missing selected following audit row.');
  }
}
function task(action,state){
  if(action==='not_selected')return 'not_selected';
  if(action==='defer')return 'deferred';
  if(action==='manual_client_evaluation')return 'manual_evaluation_not_established';
  if(action==='separate_invocation_and_outcome_checks')return 'invocation_and_outcome_not_established';
  if(action==='inspect_manually')return 'manual_inspection_required';
  if(['no_new_capture','capture_not_strictly_after_review','project_binding_changed','new_capture_stale'].includes(state))return 'await_fresh_audit';
  if(action==='request_new_audit')return 'fresh_audit_returned';
  if(PREVIEW.has(action))return state==='new_exact_desired_file'?'review_file_match_separately':'file_discrepancy_remains';
  throw Error('Unsupported reviewed follow-up action.');
}
async function inspectPreparationPopulation(preparations,basis,plan,baseline){
  need(Array.isArray(preparations)&&preparations.length<=baseline.original_checkpoint.scope.project_count,'Invalid returned preparation population.');
  const by=index(preparations,p=>p.project_id,'returned preparation project'),out=new Map();
  const projects=new Set(plan.rows.filter(r=>PREVIEW.has(r.action)).map(r=>r.project_id));
  for(const [id,p] of by){
    exact(p,['project_id','receipt','receiptPin'],'original operator preparation receipt input');
    need(projects.has(id),'Returned preparation outside reviewed preview population.');
    const order=await R.makeProjectRemediationOrder(basis.inputs,basis.candidates,basis.candidates.candidates_sha256,plan,baseline.plan_sha256,id,true);
    await R.inspectPreparationReceipt(p.receipt,p.receiptPin,order,order.order_sha256,baseline.plan_sha256,order.bundle_sha256,order.expected_audit_sha256);
    out.set(id,{order_sha256:order.order_sha256,preparation_sha256:p.receiptPin,receipt:p.receipt});
  }
  return out;
}
function preparationRow(d,returned){
  if(!PREVIEW.has(d.action))return {preparation_state:'not_applicable',order_sha256:null,preparation_sha256:null,preview_sha256:null};
  if(!returned)return {preparation_state:'no_returned_preparation',order_sha256:null,preparation_sha256:null,preview_sha256:null};
  const r=returned.receipt.operations.find(r=>r.skill_name===d.skill_name);
  need(r&&r.desired_package_sha256===d.desired_package_sha256&&r.action===d.action,'Returned preview differs from exact reviewed action.');
  return {preparation_state:'declared_preparation_returned',order_sha256:returned.order_sha256,preparation_sha256:returned.preparation_sha256,preview_sha256:r.preview_sha256};
}
export async function reviewFollowup({library,libraryPin,baseline,baselinePin,following,followingPin,preparations=[]},confirmed){
  need(confirmed===true,'Explicit remediation follow-up review required.');
  await inspectFollowupBaseline(baseline,baselinePin,library,libraryPin);
  await F.inspectFleetCheckpoint(following,followingPin);
  const before=baseline.original_checkpoint,plan=baseline.original_plan;
  need(following.scope_sha256===before.scope_sha256&&equal(following.scope,before.scope),'Follow-up requires the same exact frozen assignment scope.');
  need(following.report.declared_review_minute>=baseline.baseline_review_minute,'Following review predates the baseline.');
  appendOnly(before.ledger,following.ledger);
  const basis=await validatedPlan(library,libraryPin,before,baseline.checkpoint_sha256,plan,baseline.plan_sha256);
  const receipts=await inspectPreparationPopulation(preparations,basis,plan,baseline);
  const old=latest(before.ledger),current=latest(following.ledger),after=index(following.report.assignment_rows,key,'following assignment');
  need(after.size===plan.assignment_count,'Following assignment denominator differs.');
  const rows=plan.rows.map(d=>{
    const row=after.get(key(d)),a=old.get(d.project_id),b=current.get(d.project_id);
    need(row&&row.package_sha256===d.desired_package_sha256,'Following assignment package differs.');
    const state=observation(d,a,b,row,baseline.baseline_review_minute,following.report.declared_review_minute,before.scope.maximum_return_age_minutes);
    const prep=preparationRow(d,receipts.get(d.project_id));
    return {project_id:d.project_id,skill_name:d.skill_name,desired_package_sha256:d.desired_package_sha256,
      selected_action:d.action,decision_review_sha256:d.decision_review_sha256,baseline_review_state:d.review_state,
      baseline_capture_sha256:d.capture_sha256,following_review_state:row.review_state,
      following_capture_sha256:row.capture_sha256,following_audit_sha256:row.audit_sha256,
      following_declared_capture_minute:row.declared_capture_minute,following_declared_current_skill_sha256:row.declared_current_skill_sha256,
      observation_state:state,task_state:task(d.action,state),...prep,
      actual_action_performed_verified:false,original_project_files_independently_read:false};
  });
  const result=await seal(REPORT,{baseline_sha256:baselinePin,plan_sha256:baseline.plan_sha256,scope_sha256:baseline.scope_sha256,
    following_checkpoint_sha256:followingPin,following_ledger_sha256:following.ledger_sha256,
    following_report_sha256:following.report_sha256,baseline_review_minute:baseline.baseline_review_minute,
    following_review_minute:following.report.declared_review_minute,assignment_count:rows.length,
    selected_decision_count:plan.selected_decision_count,preview_operation_count:plan.preview_operation_count,
    returned_preparation_project_count:receipts.size,rows,
    observation_counts:counts(rows,'observation_state',OBSERVATION_STATES),task_counts:counts(rows,'task_state',TASK_STATES),
    preview_with_new_exact_file_count:rows.filter(r=>PREVIEW.has(r.selected_action)&&r.observation_state==='new_exact_desired_file').length,
    preview_with_returned_preparation_count:rows.filter(r=>r.preparation_state==='declared_preparation_returned').length,
    declared_time_only:true,includes_private_instruction_text:false,original_project_files_independently_read:false,
    append_only_return_history_verified:true,...flags()},'followup_sha256');
  budget(result);return result;
}
export async function verifyFollowupReport(report,expected,inputs){
  await verify(report,expected,REPORT,'followup_sha256');
  const rebuilt=await reviewFollowup(inputs,true);
  need(equal(report,rebuilt),'Exact remediation follow-up report differs.');
  return rebuilt;
}
const DISPOSITION_STATES=['retain_open','request_independent_verification','defer_with_review','close_review_task_only'];
export async function makeDispositions(inputs,report,reportPin,spec,confirmed){
  need(confirmed===true,'Explicit independent human review disposition required.');
  await verifyFollowupReport(report,reportPin,inputs);
  exact(spec,['reviewer_id','review_record_sha256','decisions'],'follow-up human disposition declaration');
  ident(spec.reviewer_id,'opaque reviewer');pin(spec.review_record_sha256,'retained overall review');
  need(Array.isArray(spec.decisions)&&spec.decisions.length>0&&spec.decisions.length<=report.selected_decision_count,'Invalid human disposition population.');
  const selected=index(spec.decisions,key,'selected review disposition'),by=index(report.rows,key,'reviewed assignment');
  for(const d of spec.decisions){
    exact(d,['project_id','skill_name','disposition','decision_review_sha256'],'explicit human disposition');
    const r=by.get(key(d));need(r&&r.selected_action!=='not_selected'&&DISPOSITION_STATES.includes(d.disposition),'Disposition outside selected review task.');
    pin(d.decision_review_sha256,'independent disposition review');
    // Closing a review task is an administrative action only, never
    // certification that a file was changed, an agent invoked, or a case won.
  }
  const rows=report.rows.map(r=>{
    const d=selected.get(key(r));
    return {project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
      selected_action:r.selected_action,observation_state:r.observation_state,task_state:r.task_state,
      disposition:d?.disposition??'no_disposition',decision_review_sha256:d?.decision_review_sha256??null};
  });
  return seal(DISPOSITIONS,{followup_sha256:reportPin,baseline_sha256:report.baseline_sha256,
    reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,
    assignment_count:rows.length,selected_decision_count:report.selected_decision_count,reviewed_disposition_count:spec.decisions.length,rows,
    disposition_counts:counts(rows,'disposition',[...DISPOSITION_STATES,'no_disposition']),
    administrative_review_disposition_only:true,includes_private_instruction_text:false,...flags()},'dispositions_sha256');
}
export async function verifyDispositions(document,expected,inputs,report,reportPin){
  await verify(document,expected,DISPOSITIONS,'dispositions_sha256');
  const decisions=document.rows.filter(r=>r.disposition!=='no_disposition').map(r=>({project_id:r.project_id,skill_name:r.skill_name,
    disposition:r.disposition,decision_review_sha256:r.decision_review_sha256}));
  const rebuilt=await makeDispositions(inputs,report,reportPin,{reviewer_id:document.reviewer_id,review_record_sha256:document.review_record_sha256,decisions},true);
  need(equal(document,rebuilt),'Exact retained human review dispositions differ.');
  return rebuilt;
}
