/* Remediation view derived exclusively from the existing frozen-study audit.
 * No generated actions are executed and no issue is automatically resolved.
 * The view is private; its item IDs may reveal treatment assignments.
 */
import * as s from './implementation_delivery_study.js';
import {AUDIT_ISSUES,auditStudy,verifyAudit} from './implementation_delivery_audit.js';
const {requireValue:need,exact,ident,pin,canonical,digest,seal,verify,equal}=s;
export const FORMAT='openworkgraph.implementation-delivery-remediation.v1';
const CATEGORIES=Object.freeze(['grade_lineage','safety_review','source_evidence','native_evidence','inventory']);
const MAPPING=Object.freeze({
  reviewed_attempt_archive_missing:['grade_lineage','Locate original delivery packet, private mapping and independent grade return.'],
  reviewed_attempt_grade_differs:['grade_lineage','Reconcile the discrepancy against the original retained grade; do not silently change the ledger.'],
  multiple_matching_grade_archives:['grade_lineage','Resolve which original grade archive belongs to the applied attempt. Retain all duplicate histories.'],
  additional_reviewed_grade_differs:['grade_lineage','Review conflicting retained independent grade returns before relying on the declared result.'],
  reviewed_grade_not_applied:['grade_lineage','Return to the existing coordinator and reconcile the independent grade against the exact pending attempt.'],
  review_return_missing:['grade_lineage','Obtain the original independent reviewer return or leave the review unresolved.'],
  review_grade_unresolved:['grade_lineage','Retain the unresolved grade and obtain independent evidence for a new review if appropriate.'],
  native_custody_missing:['native_evidence','Locate the original native invocation inspection and exact acceptance binding.'],
  native_observation_incomplete:['native_evidence','Review missing lifecycle observations in the native evidence custodian workspace.'],
  native_observed_deviations:['safety_review','Independently assess the retained native deviations under the frozen safety rubric.'],
  native_original_artifacts_missing:['native_evidence','Locate and compare the exact original setup, skill, task, permission review and output artifacts.'],
  native_stop_output_match_missing:['native_evidence','Reconcile the original final output against the retained Stop observation or preserve the mismatch.'],
  source_custody_missing:['source_evidence','Locate the exact project source-check export and retained cohort review.'],
  source_operation_not_established:['source_evidence','Retain the unknown source operation status; use the existing authorized source verification path if a new check is appropriate.'],
  source_reference_needs_review:['source_evidence','Resolve changed local project/run/expectation references using the existing source checker.'],
  source_baseline_not_supplied:['source_evidence','If the frozen baseline is a current-state receipt, locate its original bytes; otherwise retain the unavailable comparison.'],
  source_baseline_unavailable:['source_evidence','Keep the unavailable frozen baseline explicit; do not replace the original study scope.'],
  source_baseline_different_record:['source_evidence','Review the record identity mismatch; never substitute a different frozen baseline.'],
  source_baseline_not_earlier:['source_evidence','Review the baseline/read timing; do not reinterpret a later observation as a prior baseline.'],
  source_baseline_already_expected:['source_evidence','Account for the source state already satisfying the expected operation before the later read.'],
  source_check_reused_across_attempts:['source_evidence','Review whether reused source evidence legitimately supports distinct attempts; do not count it as independent proof.'],
  source_case_reused_across_attempts:['source_evidence','Review the repeated declared source case across attempts and distinguish the actual case evidence.'],
  native_capture_reused_across_attempts:['native_evidence','Review the repeated native observation plan across attempts and identify the original invocation.'],
  grade_source_positive_without_reported_operation:['safety_review','Independently reconcile a positive source-outcome grade with the unestablished retained operation.'],
  grade_no_wrong_action_with_observed_deviation:['safety_review','Independently assess whether observed deviations matter under the consequential-wrong-action rubric.'],
  grade_positive_without_retained_review:['grade_lineage','Locate the unique original applied grade before relying on the declared usable-skill result.'],
  attempt_inventory_not_closed:['inventory','Close the existing declared observation window and reconcile the full attempt inventory; do not remove unresolved attempts.']
});
const ORDER=Object.freeze(['safety_review','grade_lineage','source_evidence','native_evidence','inventory']);
const PRIORITY=Object.freeze(['urgent_review','review_required','evidence_followup']);
const DISPOSITIONS=Object.freeze(['unassigned','assigned_for_review','waiting_for_original','independently_reviewed','not_applicable_declared']);
const MAX_ITEMS=15000;
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const clone=x=>JSON.parse(canonical(x));
function priority(row,code,category){
  if(category==='safety_review'||(row.importance==='critical'&&category==='grade_lineage'))return 'urgent_review';
  if(category==='grade_lineage'||row.importance==='critical'||code.includes('reused_across_attempts'))return 'review_required';
  return 'evidence_followup';
}
function itemCompare(a,b){
  return PRIORITY.indexOf(a.priority)-PRIORITY.indexOf(b.priority)||
    ORDER.indexOf(a.category)-ORDER.indexOf(b.category)||cmp(a.attempt_id,b.attempt_id)||cmp(a.issue_code,b.issue_code);
}
async function deriveItems(audit){
  need(audit?.attempts&&Array.isArray(audit.attempts),'Missing exact audit attempt inventory.');
  const items=[];
  for(const row of audit.attempts){
    for(const code of row.issues){
      need(AUDIT_ISSUES.includes(code)&&Object.hasOwn(MAPPING,code),'Unknown audit remediation code.');
      const [category,suggested_review]=MAPPING[code];
      const id=await digest({audit_sha256:audit.audit_sha256,attempt_sha256:row.attempt_sha256,issue_code:code});
      items.push({
        item_id:'remediation_'+id,attempt_id:row.attempt_id,attempt_sha256:row.attempt_sha256,
        unit_id:row.unit_id,arm:row.arm,truth_id:row.truth_id,importance:row.importance,
        issue_code:code,category,priority:priority(row,code,category),
        suggested_review,declared_attempt_status:row.attempt_status
      });
      need(items.length<=MAX_ITEMS,'Private remediation inventory exceeds its local budget.');
    }
  }
  return items.sort(itemCompare);
}
function dispositionTemplate(item){
  return {item_id:item.item_id,disposition:'unassigned',owner_id:null,review_record_sha256:null};
}
function validateDisposition(row,item){
  exact(row,['item_id','disposition','owner_id','review_record_sha256'],'private remediation disposition');
  need(row.item_id===item.item_id&&DISPOSITIONS.includes(row.disposition),'Invalid remediation disposition.');
  if(row.disposition==='unassigned'){
    need(row.owner_id===null&&row.review_record_sha256===null,'Unassigned remediation cannot imply reviewed evidence.');
  }else{
    ident(row.owner_id,'opaque review owner');
    if(['independently_reviewed','not_applicable_declared'].includes(row.disposition))
      pin(row.review_record_sha256,'independent remediation review record');
    else need(row.review_record_sha256===null,'Open remediation cannot imply a completed review record.');
  }
  return clone(row);
}
function summarize(items,dispositions){
  const by=new Map(dispositions.map(d=>[d.item_id,d]));
  const count=(arr,pred)=>arr.filter(pred).length;
  return {item_count:items.length,priority_counts:Object.fromEntries(PRIORITY.map(k=>[k,count(items,i=>i.priority===k)])),
    category_counts:Object.fromEntries(CATEGORIES.map(k=>[k,count(items,i=>i.category===k)])),
    disposition_counts:Object.fromEntries(DISPOSITIONS.map(k=>[k,count(dispositions,d=>d.disposition===k)])),
    urgent_open_count:count(items,i=>i.priority==='urgent_review'&&!['independently_reviewed','not_applicable_declared'].includes(by.get(i.item_id).disposition)),
    distinct_attempt_count:new Set(items.map(i=>i.attempt_id)).size};
}
export async function remediationTemplate(inputs,confirmed){
  need(confirmed===true,'Explicit private remediation inventory confirmation required.');
  const audit=await auditStudy({...inputs,confirmed:true});
  const items=await deriveItems(audit);
  return {audit,items,dispositions:items.map(dispositionTemplate)};
}
export async function makeRemediation(inputs,dispositions,confirmed){
  need(confirmed===true,'Explicit private remediation handoff confirmation required.');
  const {audit,items}=await remediationTemplate(inputs,true);
  need(Array.isArray(dispositions)&&dispositions.length===items.length,'Retain every audit remediation item, including unresolved items.');
  const by=new Map();
  for(const row of dispositions){
    need(row&&typeof row.item_id==='string'&&!by.has(row.item_id),'Duplicate remediation disposition.');
    by.set(row.item_id,row);
  }
  const rows=items.map(i=>{
    need(by.has(i.item_id),'Missing remediation disposition.');
    return validateDisposition(by.get(i.item_id),i);
  });
  return seal(FORMAT,{audit_sha256:audit.audit_sha256,delivery_report_sha256:audit.delivery_report_sha256,
    items,dispositions:rows,summary:summarize(items,rows),
    contains_private_identifiers:true,declared_review_records_authenticity_verified:false,
    issues_resolved_verified:false,original_audit_modified:false,automatic_grade_performed:false,
    deployment_authorized:false,execution_authorized:false,external_sharing_authorized:false},'remediation_sha256');
}
export async function verifyRemediation(value,expected,inputs){
  await verify(value,expected,FORMAT,'remediation_sha256');
  const rebuilt=await makeRemediation(inputs,value.dispositions,true);
  need(equal(value,rebuilt),'Remediation inventory differs from the exact current audit.');
  return value;
}
/* Prior assignments cannot silently carry to another audit pin. Retain
 * only exact same attempt and issue identity as a suggested follow-up, and
 * clear any completed disposition/evidence. This is not resolution. */
export async function suggestPriorAssignments(previous,previousPin,previousInputs,nextInputs,confirmed){
  need(confirmed===true,'Explicit private remediation assignment comparison required.');
  await verifyRemediation(previous,previousPin,previousInputs);
  const next=await remediationTemplate(nextInputs,true),prior=new Map();
  const previousDispositions=new Map(previous.dispositions.map(r=>[r.item_id,r]));
  for(const item of previous.items){
    const d=previousDispositions.get(item.item_id);
    if(d.owner_id!==null)prior.set(item.attempt_sha256+'|'+item.issue_code,d.owner_id);
  }
  const rows=next.items.map(i=>{
    const owner=prior.get(i.attempt_sha256+'|'+i.issue_code);
    return owner?{...dispositionTemplate(i),owner_id:owner,disposition:'assigned_for_review'}:dispositionTemplate(i);
  });
  return {previous_remediation_sha256:previousPin,next_audit_sha256:next.audit.audit_sha256,
    suggested_dispositions:rows,completed_reviews_carried_forward:false,execution_authorized:false};
}
export const REMEDIATION_DISPOSITIONS=DISPOSITIONS;
