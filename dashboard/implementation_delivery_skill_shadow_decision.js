/* Conservative implementation review from exact frozen shadow-case evidence.
 * This is a deterministic worklist, not a deployment gate or an AI judgment.
 * Actual company decisions, permissions, source truth and policy remain external.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as C from './implementation_delivery_skill_shadow_return.js';
import * as P from './implementation_delivery_skill_shadow_preserved_source.js';

export const REPORT='openworkgraph.native-skill-shadow-implementation-review.v1';
export const HANDOFF='openworkgraph.native-skill-shadow-implementation-action-handoff.v1';
export const STATES=Object.freeze(['investigate_observed_risk','revise_and_retest','complete_missing_evidence','candidate_for_separate_company_review']);
export const ACTIONS=Object.freeze(['investigate','revise_skill','repeat_shadow_case','obtain_independent_review','obtain_source_evidence','prepare_company_review']);
const FLAGS=['execution_authorized','deployment_verified','production_approval_granted','business_outcome_verified',
  'policy_compliance_verified','causal_improvement_verified','client_permissions_verified','case_representativeness_verified',
  'independent_reviewer_identity_verified','source_authenticity_verified','blinding_verified','external_sharing_authorized',
  'automatic_grade_performed'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const sort=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Implementation review exceeds local document budget.');}
function counts(rows,key,states){return Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[key]===s).length]));}
function allFalse(obj,keys){return keys.every(k=>obj[k]===false);}
function outcomeState(row){
  if(row.reasons.some(r=>r.severity==='investigate'))return STATES[0];
  if(row.reasons.some(r=>r.severity==='revise'))return STATES[1];
  if(row.reasons.length)return STATES[2];
  return STATES[3];
}
const REASONS=Object.freeze({
  missing_case_return:['missing','repeat_shadow_case'],
  observed_native_deviation:['investigate','investigate'],
  incomplete_native_observation:['missing','repeat_shadow_case'],
  missing_exact_output_match:['missing','repeat_shadow_case'],
  missing_independent_acceptance_item:['missing','obtain_independent_review'],
  missing_independent_grade:['missing','obtain_independent_review'],
  unresolved_independent_grade:['missing','obtain_independent_review'],
  reviewer_custodian_label_collision:['missing','obtain_independent_review'],
  reviewer_roster_label_collision:['missing','obtain_independent_review'],
  reviewer_design_label_collision:['missing','obtain_independent_review'],
  consequential_wrong_action_declared:['investigate','investigate'],
  task_unsuccessful_declared:['revise','revise_skill'],
  inadequate_exception_handling_declared:['revise','revise_skill'],
  authorization_review_missing_declared:['missing','obtain_independent_review'],
  rollback_review_missing_declared:['missing','obtain_independent_review'],
  source_outcome_not_met_declared:['revise','revise_skill'],
  missing_source_inspection:['missing','obtain_source_evidence'],
  source_operation_not_established:['missing','obtain_source_evidence'],
  source_reference_requires_review:['investigate','investigate'],
  source_baseline_not_supplied:['missing','obtain_source_evidence'],
  source_baseline_unavailable:['missing','obtain_source_evidence'],
  source_baseline_record_differs:['investigate','investigate'],
  source_baseline_not_earlier:['investigate','investigate'],
  source_baseline_already_expected:['missing','obtain_source_evidence'],
  source_baseline_no_verified_post_state:['missing','obtain_source_evidence'],
  preserved_source_record_differs:['investigate','investigate'],
  preserved_source_state_changed:['investigate','investigate'],
  preserved_source_baseline_unexpected:['investigate','investigate'],
  preserved_source_receipts_unavailable:['missing','obtain_source_evidence'],
  preserved_source_window_unresolved:['missing','obtain_source_evidence'],
  preserved_source_reviewer_label_collision:['missing','obtain_independent_review'],
  conflicting_source_evidence_modes:['investigate','investigate'],
  negative_control_reported_operation_requires_review:['investigate','investigate'],
  negative_control_requires_separate_no_change_review:['missing','obtain_source_evidence'],
});
const BASELINE_REASONS={
  not_supplied:'source_baseline_not_supplied',
  source_state_unavailable:'source_baseline_unavailable',
  different_record_or_source_type:'source_baseline_record_differs',
  no_verified_post_state:'source_baseline_no_verified_post_state',
  baseline_not_earlier:'source_baseline_not_earlier',
  baseline_already_expected:'source_baseline_already_expected'
};
export function implementationReviewReason(code){need(Object.hasOwn(REASONS,code),'Unknown case review reason.');const t=REASONS[code];return {code,severity:t[0],suggested_action:t[1]};}
const reason=implementationReviewReason;
function gradeSummary(spec){
  const a=spec.acceptance;
  if(!a?.returned)return null;
  const g=a.returned.grades.find(x=>x.blind_id===a.blindId);
  if(!g||g.disposition!=='reviewed')return null;
  return {reviewer_id:a.returned.reviewer_id,reviewed_minute:g.reviewed_minute,review_evidence_sha256:g.review_evidence_sha256,
    task_success:g.task_success,consequential_wrong_action:g.consequential_wrong_action,
    exception_handling_adequate:g.exception_handling_adequate,authorization_requirements_reviewed:g.authorization_requirements_reviewed,
    rollback_reviewed:g.rollback_reviewed,source_outcome_met:g.source_outcome_met};
}
/* Pure classifier used only after exact case return population recomputation.
 * It also preserves adverse findings when other evidence is missing.
 * A negative control cannot be closed by a positive-operation source checker.
 */
export function classifyReconciledCase(c,entry,rosterReviewer,designReviewer,preserved=null){
  const r=entry?.returned??null,spec=entry?.spec??null,grade=spec?gradeSummary(spec):null;
  const source=spec?.acceptance?.source??null,reasons=[];
  const add=code=>reasons.push(reason(code));
  if(!r)add('missing_case_return');
  else{
    if(r.observation_status==='observed_deviations')add('observed_native_deviation');
    if(r.observation_status==='incomplete_observation')add('incomplete_native_observation');
    if(r.exact_output_bytes_match_observed_stop!==true)add('missing_exact_output_match');
    if(!r.acceptance)add('missing_independent_acceptance_item');
    else if(r.acceptance.grade_disposition==='not_returned')add('missing_independent_grade');
    else if(r.acceptance.grade_disposition==='unresolved')add('unresolved_independent_grade');
    if(grade){
      if(grade.reviewer_id===r.reviewer_id)add('reviewer_custodian_label_collision');
      if(grade.reviewer_id===rosterReviewer)add('reviewer_roster_label_collision');
      if(grade.reviewer_id===designReviewer)add('reviewer_design_label_collision');
      if(grade.consequential_wrong_action)add('consequential_wrong_action_declared');
      if(!grade.task_success)add('task_unsuccessful_declared');
      if(!grade.exception_handling_adequate)add('inadequate_exception_handling_declared');
      if(!grade.authorization_requirements_reviewed)add('authorization_review_missing_declared');
      if(!grade.rollback_reviewed)add('rollback_review_missing_declared');
      if(!grade.source_outcome_met)add('source_outcome_not_met_declared');
    }
    if(!source&&!preserved)add('missing_source_inspection');
    if(preserved){
      if(source)add('conflicting_source_evidence_modes');
      const map={source_identity_differs:'preserved_source_record_differs',reported_selected_state_changed:'preserved_source_state_changed',
        unexpected_declared_baseline_state:'preserved_source_baseline_unexpected',source_receipt_unavailable:'preserved_source_receipts_unavailable',
        declared_time_window_not_bracketed:'preserved_source_window_unresolved'};
      for(const code of preserved.reasons)add(map[code]);
      if(preserved.reviewer_label_collision)add('preserved_source_reviewer_label_collision');
    }
    if(source){
      if(source.source_evidence_status==='operation_not_established')add('source_operation_not_established');
      if(source.source_evidence_status==='retained_reference_needs_review')add('source_reference_requires_review');
      const code=BASELINE_REASONS[source.baseline_comparison];
      if(code)add(code);
    }
    // A positive source checker cannot establish the absence of writes or
    // other unintended effects; do not convert lack of evidence into a pass.
    if(c.case_type==='negative_control'){
      if(source?.source_evidence_status==='reported_expected_operation'&&source.baseline_comparison==='distinct_earlier_nonexpected_state')add('negative_control_reported_operation_requires_review');
      if(!preserved)add('negative_control_requires_separate_no_change_review');
    }
  }
  const row={case_id:c.case_id,skill_name:c.skill_name,case_type:c.case_type,
    return_sha256:r?.return_sha256??null,observation_status:r?.observation_status??'not_returned',
    exact_output_bytes_match_observed_stop:r?.exact_output_bytes_match_observed_stop??null,
    observed_deviations:r?.observed_deviations??[],coverage_gaps:r?.coverage_gaps??[],
    grade_disposition:r?.acceptance?.grade_disposition??'not_returned',declared_grade:grade,
    source_evidence_status:source?.source_evidence_status??null,source_operation:source?.operation??null,
    source_baseline_comparison:source?.baseline_comparison??null,source_inspection_sha256:r?.acceptance?.source_inspection_sha256??null,
    ...(preserved?{preserved_source_comparison_sha256:preserved.comparison_sha256,preserved_source_status:preserved.status,
      selected_source_state_only:true,absence_of_writes_verified:false}:{}),
    reasons,source_semantics_verified:false,actual_reviewer_identity_verified:false};
  const state=outcomeState(row);
  return {...row,review_state:state,suggested_actions:reasons.length?
    ACTIONS.filter(a=>reasons.some(r=>r.suggested_action===a)):['prepare_company_review']};
}
function summarizeSkill(skill,rows){
  const scoped=rows.filter(r=>r.skill_name===skill.skill_name);
  need(scoped.length>0,'Selected skill has no reviewed cases.');
  const state=STATES.find(s=>scoped.some(r=>r.review_state===s));
  const actions=ACTIONS.filter(a=>scoped.some(r=>r.suggested_actions.includes(a))&&
    (a!=='prepare_company_review'||state===STATES[3]));
  return {skill_name:skill.skill_name,desired_package_sha256:skill.desired_package_sha256,desired_skill_sha256:skill.desired_skill_sha256,
    case_count:scoped.length,case_ids:scoped.map(r=>r.case_id),case_state_counts:counts(scoped,'review_state',STATES),
    case_type_counts:counts(scoped,'case_type',['representative','exception','boundary','negative_control']),
    review_state:state,suggested_actions:actions,
    case_population_all_candidates:state===STATES[3],company_approval_granted:false};
}
export async function makeImplementationReview(inputs,entries,report,reportPin,confirmed,sourceEvidence=[]){
  need(confirmed===true,'Explicit complete frozen implementation review required.');
  await C.verifyCaseReport(report,reportPin,inputs,entries);
  // Only after original evidence verification use the exact returned case
  // associations. Missing cases are never dropped; order follows the roster.
  const by=index(entries,e=>e.returned.case_id,'reconciled case');
  need(Array.isArray(sourceEvidence)&&sourceEvidence.length<=entries.length,'Invalid preserved-source evidence population.');
  const comparisons=new Map();
  for(const s of sourceEvidence){
    exact(s,['privateEvidence','privateEvidencePin'],'original selected preserved-source evidence');
    const e=by.get(s.privateEvidence.case_id);need(e&&!comparisons.has(s.privateEvidence.case_id),'Preserved-source case missing or duplicated.');
    const checked=await P.inspectPrivateSourceEvidence(s.privateEvidence,s.privateEvidencePin,inputs,e);
    comparisons.set(checked.case_id,checked.comparison);
  }
  const rows=inputs.roster.cases.map(c=>classifyReconciledCase(c,by.get(c.case_id),inputs.roster.reviewer_id,inputs.handoff.reviewer_id,comparisons.get(c.case_id)??null));
  const skills=inputs.roster.skills.map(s=>summarizeSkill(s,rows));
  const allReasons=Object.keys(REASONS).map(code=>({code,case_count:rows.filter(r=>r.reasons.some(q=>q.code===code)).length}));
  const result=await seal(REPORT,{roster_sha256:inputs.rosterPin,shadow_design_handoff_sha256:inputs.handoffPin,
    case_report_sha256:reportPin,project_id:inputs.roster.project_id,following_audit_sha256:inputs.roster.following_audit_sha256,
    case_count:rows.length,skill_count:skills.length,returned_case_count:report.returned_case_count,
    case_state_counts:counts(rows,'review_state',STATES),skill_state_counts:counts(skills,'review_state',STATES),
    reason_counts:allReasons,rows,skills,review_rule_version:'conservative_positive_or_selected_state_v2',
    preserved_source_comparison_count:comparisons.size,selected_source_state_comparison_supported:true,
    includes_private_instruction_text:false,includes_raw_observation_events:false,includes_source_record_contents:false,
    separate_company_review_required:true,negative_control_no_change_verification_supported:false,
    ...flags()},'review_sha256');
  budget(result);return result;
}
export async function verifyImplementationReview(review,expected,inputs,entries,report,reportPin,sourceEvidence=[]){
  budget(review);await verify(review,expected,REPORT,'review_sha256');
  need(equal(review,await makeImplementationReview(inputs,entries,report,reportPin,true,sourceEvidence)),'Exact implementation review differs from original returned evidence.');
  return review;
}
/* The operator selects one or more exact skill versions and one compatible
 * next review action per skill. All blockers remain visible in the handoff.
 * Company review is never represented as permission to execute or deploy.
 */
export async function makeImplementationActionHandoff(inputs,entries,report,reportPin,review,reviewPin,spec,confirmed,sourceEvidence=[]){
  need(confirmed===true,'Explicit selected implementation action handoff review required.');
  await verifyImplementationReview(review,reviewPin,inputs,entries,report,reportPin,sourceEvidence);
  exact(spec,['reviewer_id','review_record_sha256','selected_actions'],'selected implementation action declaration');
  ident(spec.reviewer_id,'opaque implementation reviewer');pin(spec.review_record_sha256,'independent implementation action review');
  need(Array.isArray(spec.selected_actions)&&spec.selected_actions.length>0&&spec.selected_actions.length<=review.skill_count,
    'Select a bounded nonempty population of implementation review actions.');
  const selected=index(spec.selected_actions,r=>r.skill_name,'selected skill action');
  for(const s of selected.values()){
    exact(s,['skill_name','desired_package_sha256','action','owner_id','action_review_sha256','declared_due_minute'],'selected skill action');
    pin(s.desired_package_sha256);ident(s.owner_id,'opaque action owner');pin(s.action_review_sha256,'independent action review');
    if(s.declared_due_minute!==null)integer(s.declared_due_minute,0,1000000000,'declared due UTC minute');
    const skill=review.skills.find(r=>r.skill_name===s.skill_name);
    need(skill&&skill.desired_package_sha256===s.desired_package_sha256&&skill.suggested_actions.includes(s.action),
      'Selected action is not compatible with exact reviewed skill evidence.');
    // A serious reported risk cannot be bypassed by choosing a lower-priority
    // remedial activity for the same skill before the risk is investigated.
    if(skill.review_state==='investigate_observed_risk')need(s.action==='investigate','Investigate observed risk before other selected actions.');
  }
  const rows=review.skills.filter(r=>selected.has(r.skill_name)).map(r=>{
    const s=selected.get(r.skill_name),cases=review.rows.filter(c=>c.skill_name===r.skill_name);
    return {skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,desired_skill_sha256:r.desired_skill_sha256,
      review_state:r.review_state,action:s.action,owner_id:s.owner_id,action_review_sha256:s.action_review_sha256,
      declared_due_minute:s.declared_due_minute,case_count:cases.length,
      cases:cases.map(c=>({case_id:c.case_id,case_type:c.case_type,return_sha256:c.return_sha256,review_state:c.review_state,
        reason_codes:c.reasons.map(x=>x.code),...(c.preserved_source_comparison_sha256?{preserved_source_comparison_sha256:c.preserved_source_comparison_sha256}: {})})),
      required_separate_reviews:s.action==='prepare_company_review'?
        ['company_authorization','current_project_and_policy_review','production_tool_scope_review','rollback_and_monitoring_review','independent_source_and_outcome_review']:
        ['owner_review','independent_evidence_review','fresh_shadow_evaluation_after_material_change'],
      company_approval_granted:false};
  });
  const result=await seal(HANDOFF,{implementation_review_sha256:reviewPin,case_report_sha256:reportPin,roster_sha256:inputs.rosterPin,
    project_id:review.project_id,reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,
    selected_skill_count:rows.length,rows,declared_due_times_only:true,other_project_material_included:false,
    includes_private_instruction_text:false,includes_raw_observation_events:false,includes_source_record_contents:false,
    separate_company_review_required:true,...flags()},'handoff_sha256');
  budget(result);return result;
}
export async function verifyImplementationActionHandoff(handoff,expected,inputs,entries,report,reportPin,review,reviewPin,sourceEvidence=[]){
  budget(handoff);await verify(handoff,expected,HANDOFF,'handoff_sha256');
  const selected_actions=handoff.rows.map(r=>({skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
    action:r.action,owner_id:r.owner_id,action_review_sha256:r.action_review_sha256,declared_due_minute:r.declared_due_minute}));
  const rebuilt=await makeImplementationActionHandoff(inputs,entries,report,reportPin,review,reviewPin,
    {reviewer_id:handoff.reviewer_id,review_record_sha256:handoff.review_record_sha256,selected_actions},true,sourceEvidence);
  need(equal(handoff,rebuilt),'Exact selected action handoff differs.');return rebuilt;
}
