/* Independently reviewed local byte comparisons for exact current owner submissions.
 * Neither a matching byte digest nor a review declaration establishes evidence truth.
 */
import {canonical,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as O from './implementation_delivery_skill_portfolio_owner.js';
import {MAX_MINUTE} from './implementation_delivery_skill_portfolio.js';

export const FORMAT='openworkgraph.native-skill-owner-evidence-intake.v1';
export const DISPOSITIONS=Object.freeze(['not_examined','original_unavailable','reference_not_raw_sha256','compared_raw_sha256']);
export const RESULTS=Object.freeze(['not_examined','original_unavailable','reference_not_raw_sha256','raw_digest_matches','raw_digest_differs']);
const MAX_FILE=16*1024*1024;
const MAX_DOCUMENT=256*1024;
const flags=()=>({
  source_authenticity_verified:false,source_truth_verified:false,
  evidence_semantic_sufficiency_verified:false,reviewer_identity_verified:false,
  independent_review_verified:false,work_completion_verified:false,
  implementation_review_changed:false,production_approval_granted:false,
  execution_authorized:false,deployment_verified:false,business_outcome_verified:false,
  original_file_bytes_included:false,external_sharing_authorized:false,
  declared_time_only:true
});
function budget(v){
  need(new TextEncoder().encode(canonical(v)).byteLength<=MAX_DOCUMENT,'Owner evidence intake exceeds document budget.');
}
function checkBasis(b){
  need(b&&b.scope&&b.portfolioLedger&&b.report&&b.ownerLedger&&b.followup,'Exact current owner follow-up basis required.');
}
async function verifiedBasis(b){
  checkBasis(b);
  await O.verifyOwnerFollowup(b.followup,b.followupPin,b.scope,b.scopePin,
    b.portfolioLedger,b.portfolioLedgerPin,b.report,b.reportPin,b.ownerLedger,b.ownerLedgerPin);
}
function selection(b,action){
  pin(action,'selected current action');
  const current=b.followup.rows.find(x=>x.action_sha256===action);
  need(current?.owner_status==='review_submitted'&&current.fresh_project_review_required===true,
    'Select a current owner-submitted review requiring fresh project review.');
  const latest=b.ownerLedger.events.find(e=>e.return_sha256===current.latest_owner_return_sha256);
  need(latest,'Exact current owner return missing.');
  const row=latest.returned.rows.find(x=>x.action_sha256===action);
  need(row&&row.status==='review_submitted'&&row.status_review_sha256===current.status_review_sha256,
    'Original current submission differs.');
  need(row.evidence_sha256s.length===current.evidence_reference_count&&row.evidence_sha256s.length>0&&
    row.evidence_sha256s.length<=O.MAX_EVIDENCE_PINS,'Original reference denominator differs.');
  return {current,latest,row};
}
export async function inspectSubmission(b,action){
  await verifiedBasis(b);
  const {current,latest,row}=selection(b,action);
  return {action_sha256:action,project_id:current.project_id,skill_name:current.skill_name,
    owner_id:latest.returned.owner_id,owner_return_sha256:latest.return_sha256,
    packet_sha256:latest.packet_sha256,declared_received_minute:latest.declared_received_minute,
    evidence_sha256s:row.evidence_sha256s.slice()};
}
export async function compareLocalFile(file){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX_FILE&&typeof file.arrayBuffer==='function',
    'Choose a nonempty original file within the 16 MiB byte budget.');
  const bytes=await file.arrayBuffer();
  need(bytes.byteLength===file.size,'Selected file size changed during local read.');
  const raw=await crypto.subtle.digest('SHA-256',bytes);
  return {observed_raw_sha256:Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join(''),
    observed_byte_count:bytes.byteLength};
}
function referenceRow(ref,v){
  exact(v,['reference_sha256','disposition','observed_raw_sha256','observed_byte_count','review_record_sha256'],'owner evidence disposition');
  need(v.reference_sha256===ref&&DISPOSITIONS.includes(v.disposition),'Unknown or mismatched evidence reference disposition.');
  const compared=v.disposition==='compared_raw_sha256';
  if(compared){pin(v.observed_raw_sha256,'observed raw digest');integer(v.observed_byte_count,1,MAX_FILE,'observed byte count');}
  else need(v.observed_raw_sha256===null&&v.observed_byte_count===null,'Only a raw comparison may retain measured byte metadata.');
  if(v.disposition==='not_examined')need(v.review_record_sha256===null,'Unexamined reference cannot assert a review record.');
  else pin(v.review_record_sha256,'independent evidence review record');
  return {...v,result:compared?(v.observed_raw_sha256===ref?'raw_digest_matches':'raw_digest_differs'):v.disposition};
}
export async function makeIntake(b,spec,confirmed){
  need(confirmed===true,'Explicit local owner evidence reconciliation required.');
  await verifiedBasis(b);
  exact(spec,['action_sha256','reviewer_id','review_record_sha256','declared_review_minute','references'],'selected evidence intake');
  const {current,latest,row}=selection(b,spec.action_sha256);
  ident(spec.reviewer_id,'opaque reviewer label');
  need(spec.reviewer_id!==latest.returned.owner_id,'Use a declared reviewer label separate from the submitting owner.');
  pin(spec.review_record_sha256,'independent intake review record');
  integer(spec.declared_review_minute,b.followup.declared_review_minute,MAX_MINUTE,'declared intake review minute');
  need(Array.isArray(spec.references)&&spec.references.length===row.evidence_sha256s.length,'Disposition required for every exact submitted reference.');
  const by=index(spec.references,x=>x.reference_sha256,'submitted evidence reference');
  const rows=row.evidence_sha256s.map(ref=>referenceRow(ref,by.get(ref)));
  const result_counts=Object.fromEntries(RESULTS.map(s=>[s,rows.filter(x=>x.result===s).length]));
  const result=await seal(FORMAT,{
    scope_sha256:b.scopePin,portfolio_report_sha256:b.reportPin,owner_ledger_sha256:b.ownerLedgerPin,
    owner_followup_sha256:b.followupPin,action_sha256:spec.action_sha256,
    project_id:current.project_id,skill_name:current.skill_name,desired_package_sha256:current.desired_package_sha256,
    implementation_stage:current.implementation_stage,project_return_sha256:current.project_return_sha256,
    owner_id:latest.returned.owner_id,owner_return_sha256:latest.return_sha256,owner_packet_sha256:latest.packet_sha256,
    owner_status_review_sha256:row.status_review_sha256,declared_owner_receipt_minute:latest.declared_received_minute,
    reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,declared_review_minute:spec.declared_review_minute,
    reference_count:rows.length,result_counts,rows,
    all_references_raw_digest_match:result_counts.raw_digest_matches===rows.length,
    fresh_separate_project_review_required:true,...flags()
  },'intake_sha256');
  budget(result);return result;
}
export async function verifyIntake(v,expected,b){
  budget(v);await verify(v,expected,FORMAT,'intake_sha256');
  need(Array.isArray(v.rows)&&v.rows.length<=O.MAX_EVIDENCE_PINS,'Invalid owner evidence intake rows.');
  const refs=v.rows.map(x=>Object.fromEntries(['reference_sha256','disposition','observed_raw_sha256','observed_byte_count','review_record_sha256'].map(k=>[k,x[k]])));
  const rebuilt=await makeIntake(b,{action_sha256:v.action_sha256,reviewer_id:v.reviewer_id,
    review_record_sha256:v.review_record_sha256,declared_review_minute:v.declared_review_minute,references:refs},true);
  need(equal(v,rebuilt),'Intake no longer matches exact current portfolio, owner status or original reference population.');
  return v;
}
