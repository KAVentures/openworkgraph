/* Exact coordinator-side reconciliation of frozen shadow cases.
 * Original commands, policies, raw events, output and source files stay with their custodians.
 * A matching receipt is retained evidence, not proof of actual execution, identity or outcome.
 */
import {canonical,digest,exact,ident,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as C from './implementation_delivery_skill_shadow_roster.js';
import * as N from './implementation_delivery_native_inspection.js';
import * as A from './implementation_delivery_acceptance.js';
import * as S from './implementation_delivery_source_inspection.js';
import {createObserver} from './implementation_delivery_native_contract.js';
import {inspectBundleShape,MAX_BUNDLE_BYTES} from './implementation_delivery_native_bundle.js';
import {parseStrictJson} from './implementation_delivery_operator.js';

export const PREPARATION='openworkgraph.native-skill-shadow-case-preparation.v1';
export const RETURN='openworkgraph.native-skill-shadow-case-return.v1';
export const REPORT='openworkgraph.native-skill-shadow-case-report.v1';
const enc=new TextEncoder(),MAX_DOCUMENT=8*1024*1024-1;
const FLAGS=['project_identity_verified','operator_identity_verified','case_representativeness_verified',
  'case_source_association_verified','policy_compliance_verified','client_discovery_verified','client_permissions_verified',
  'skill_invocation_verified','business_outcome_verified','deployment_verified','execution_authorized',
  'external_sharing_authorized','actual_shadow_test_authorized','blindness_guaranteed'];
const falseFlags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const DECLARATIONS=['exact_selected_project_audit_rechecked','fresh_read_only_setup_review_performed','native_observation_preparation_performed'];
const NO_CHANGES=['client_started','settings_modified','project_change_performed','original_case_files_included',
  'includes_private_instruction_text','coordinator_full_private_review_reconstructed'];
const CASE_PINS=['case_review_sha256','task_sha256','policy_record_sha256','reviewed_tool_names_sha256',
  'review_rubric_sha256','source_check_spec_sha256'];
const BASIS_KEYS=['roster_sha256','shadow_design_handoff_sha256','project_id','bundle_sha256',
  'following_audit_sha256','following_capture_sha256','project_binding_sha256'];
function clone(x){return JSON.parse(canonical(x));}
function budget(x,max=MAX_DOCUMENT){need(enc.encode(canonical(x)).byteLength<=max,'Shadow evidence exceeds local document budget.');}
async function hashText(text){const raw=await crypto.subtle.digest('SHA-256',enc.encode(text));return Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join('');}
function body(x,key){return Object.fromEntries(Object.entries(x).filter(([k])=>k!==key));}
async function observerFor(...docs){
  const cache=new Map();
  for(const [doc,key] of docs){const text=canonical(body(doc,key));cache.set(text,await hashText(text));}
  return createObserver(text=>{need(cache.has(text),'Unexpected observation digest input.');return cache.get(text);});
}
function fieldsEqual(a,b,fields,label){need(fields.every(k=>a[k]===b[k]),label);}
function getCase(basis,id){
  ident(id,'shadow case');const c=basis.roster.cases.find(x=>x.case_id===id);
  need(c,'Shadow case outside frozen roster.');
  const skill=basis.roster.skills.find(x=>x.skill_name===c.skill_name);
  const entry=basis.checked.verified.find(x=>x.row.package_sha256===skill?.desired_package_sha256);
  need(skill&&entry,'Selected skill outside original project bundle.');
  return {c,skill,entry};
}
export async function inspectCaseBasis({roster,rosterPin,handoff,handoffPin,bundle,bundlePin,collectionPin,audit,auditPin}){
  return C.inspectRosterForLocalProject(roster,rosterPin,handoff,handoffPin,bundle,bundlePin,collectionPin,audit,auditPin);
}
async function expectedStage(entry){
  const r=entry.row,m=entry.checked.manifest;
  const extraction=await seal('openworkgraph.native-skill-archive-extraction.v1',{
    inspection_sha256:r.inspection_sha256,archive_file_sha256:r.archive_file_sha256,
    package_sha256:r.package_sha256,name:m.name,exact_extracted_members_verified:true,installation_performed:false,
    source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,execution_authorized:false},'extraction_sha256');
  return {skill_name:r.skill_name,package_sha256:r.package_sha256,archive_file_sha256:r.archive_file_sha256,
    inspection_sha256:r.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true};
}
async function expectedSetup(entry){
  const r=entry.row,m=entry.checked.manifest,member=m.files['claude/'+r.skill_name+'/SKILL.md'];
  return seal('openworkgraph.native-skill-project-receipt.v1',{operation:'review',package_sha256:r.package_sha256,
    packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,skill_relative_path:'.claude/skills/'+r.skill_name+'/SKILL.md',
    skill_sha256:member.sha256,exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,
    client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,
    business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
}
async function inspectPreparationInBasis(p,expected,basis){
  budget(p);await verify(p,expected,PREPARATION,'preparation_sha256');
  exact(p,['format',...BASIS_KEYS,'case_id','case_type','skill_name','package_sha256','skill_sha256','stage','setup_receipt',
    'setup_receipt_sha256','setup_file_sha256','observation_plan','observation_plan_sha256','observation_plan_file_sha256',
    'hook_fragment_file_sha256',...CASE_PINS,'reviewed_tool_count',...DECLARATIONS,...NO_CHANGES,...FLAGS,'preparation_sha256'],'local shadow preparation');
  fieldsEqual(p,basis.roster,BASIS_KEYS,'Preparation belongs to another reviewed roster or audit.');
  need(DECLARATIONS.every(k=>p[k]===true)&&[...NO_CHANGES,...FLAGS].every(k=>p[k]===false),'Unexpected preparation authority or change assertion.');
  const {c,skill,entry}=getCase(basis,p.case_id);
  fieldsEqual(p,c,['case_id','case_type','skill_name','reviewed_tool_count',...CASE_PINS],'Preparation differs from exact reviewed case.');
  need(p.package_sha256===skill.desired_package_sha256&&p.skill_sha256===skill.desired_skill_sha256,'Preparation skill version differs.');
  need(equal(p.stage,await expectedStage(entry)),'Exact selected package staging receipt differs.');
  const setup=await expectedSetup(entry),plan=p.observation_plan;
  need(equal(p.setup_receipt,setup)&&p.setup_receipt_sha256===setup.receipt_sha256,'Read-only setup receipt differs.');
  need(p.setup_file_sha256===await hashText(canonical(setup)+'\n'),'Original canonical setup file digest differs.');
  pin(p.observation_plan_sha256);pin(p.hook_fragment_file_sha256);
  const obs=await observerFor([plan,'plan_sha256'],[setup,'receipt_sha256']);
  obs.inspectPlan(plan,p.observation_plan_sha256);
  obs.inspectSetup(setup,p.setup_receipt_sha256);
  fieldsEqual(plan,p,['package_sha256','skill_sha256','skill_name','task_sha256','policy_record_sha256','setup_receipt_sha256','setup_file_sha256'],'Observation plan differs from frozen case and setup.');
  fieldsEqual(plan,setup,['packet_sha256','proposal_sha256'],'Observation plan proposal lineage differs.');
  need(plan.reviewed_tool_tags.length===c.reviewed_tool_count,'Observation tool population differs from frozen case.');
  need(p.observation_plan_file_sha256===await hashText(canonical(plan)+'\n'),'Original canonical observation plan file digest differs.');
  return {case:c,skill,entry,preparation:p};
}
export async function inspectCasePreparation(p,expected,inputs){
  return inspectPreparationInBasis(p,expected,await inspectCaseBasis(inputs));
}
export async function inspectReviewedToolNames(p,names,inputs,preparationPin){
  const {case:c}=await inspectCasePreparation(p,preparationPin,inputs);
  need(names.length===c.reviewed_tool_count&&await C.reviewedToolScopeDigest(names)===c.reviewed_tool_names_sha256,
    'Original reviewed tool-name list differs.');
  const tags=await Promise.all(names.map(n=>digest([p.observation_plan.capture_id,'tool',n])));
  need(equal(tags.sort(),p.observation_plan.reviewed_tool_tags),'Original reviewed tool tags differ.');
  return true;
}
async function inspectObservation(p,observation,observationPin,reviewPin,reviewFilePin){
  budget(observation,MAX_BUNDLE_BYTES);
  for(const v of [observationPin,reviewPin,reviewFilePin])pin(v);
  const shaped=inspectBundleShape(canonical,parseStrictJson,observation);
  need(observation.bundle_sha256===observationPin&&await digest(shaped.body)===observationPin,'Original observation bundle differs.');
  need(observation.plan_sha256===p.observation_plan_sha256&&equal(observation.plan,p.observation_plan),'Observation belongs to another prepared capture.');
  need(observation.review_sha256===reviewPin&&observation.review_file_sha256===reviewFilePin&&
    await hashText(observation.review_json)===reviewFilePin,'Original review or review file digest differs.');
  const result=await N.recomputeObservation({plan:observation.plan,planPin:p.observation_plan_sha256,events:observation.events,
    saved:shaped.review,reviewPin,setup:p.setup_receipt});
  return result;
}
async function inspectAcceptance(p,review,reviewFilePin,acceptance){
  if(acceptance===null)return null;
  exact(acceptance,['packet','packetPin','blindId','returned','returnPin','source','sourcePin','associationReviewPin'],'independent case review references');
  const {packet,packetPin,blindId,returned,returnPin,source,sourcePin,associationReviewPin}=acceptance;
  pin(associationReviewPin,'independent case association review');ident(blindId,'blind item');
  await A.inspectPacket(packet,packetPin);
  const item=packet.items.find(i=>i.blind_id===blindId);
  need(item,'Selected blind item absent from exact packet.');
  const a=item.artifact_pins;
  need(review.final.output_file_sha256!==null&&a.invocation_sha256===reviewFilePin&&a.client_setup_sha256===p.setup_file_sha256&&
    a.skill_sha256===p.skill_sha256&&a.output_sha256===review.final.output_file_sha256&&
    a.acceptance_rubric_sha256===p.review_rubric_sha256,'Blind item does not match retained case invocation, output, setup, skill and rubric.');
  let disposition='not_returned',gradePin=null,sourceEvidenceStatus=null;
  if(returned!==null){
    await A.verifyReturn(packet,packetPin,returned,returnPin);
    const grade=returned.grades.find(g=>g.blind_id===blindId);
    need(grade,'Missing exact blind item grade.');
    disposition=grade.disposition;gradePin=await digest(grade);
  }else need(returnPin===null,'Return pin without original acceptance return.');
  if(source!==null){
    await S.inspectSourceInspection(source,sourcePin,packet,packetPin);
    need(source.blind_id===blindId,'Source inspection belongs to another blind item.');
    sourceEvidenceStatus=source.source_evidence_status;
  }else need(sourcePin===null,'Source pin without original source inspection.');
  return {packet_sha256:packetPin,blind_id:blindId,association_review_sha256:associationReviewPin,
    acceptance_return_sha256:returnPin,grade_sha256:gradePin,grade_disposition:disposition,
    source_inspection_sha256:sourcePin,source_evidence_status:sourceEvidenceStatus,
    source_check_sha256:a.source_check_sha256,source_state_sha256:a.source_state_sha256,
    acceptance_rubric_sha256:a.acceptance_rubric_sha256,source_check_spec_sha256:p.source_check_spec_sha256,
    original_source_check_spec_semantics_verified:false,automatic_grade_performed:false};
}
async function makeReturnInBasis(basis,spec,confirmed){
  need(confirmed===true,'Explicit independent evidence reconciliation required.');
  exact(spec,['preparation','preparationPin','observation','observationPin','reviewPin','reviewFilePin','acceptance','reviewerId','reviewRecordPin'],'selected case evidence');
  ident(spec.reviewerId,'opaque custodian');pin(spec.reviewRecordPin,'case reconciliation review');
  const {preparation:p,preparationPin,observation,observationPin,reviewPin,reviewFilePin}=spec;
  await inspectPreparationInBasis(p,preparationPin,basis);
  const review=await inspectObservation(p,observation,observationPin,reviewPin,reviewFilePin);
  const acceptance=await inspectAcceptance(p,review,reviewFilePin,spec.acceptance);
  const result=await seal(RETURN,{roster_sha256:basis.roster.roster_sha256,case_id:p.case_id,skill_name:p.skill_name,case_type:p.case_type,
    package_sha256:p.package_sha256,preparation_sha256:preparationPin,observation_plan_sha256:p.observation_plan_sha256,
    observation_bundle_sha256:observationPin,observation_review_sha256:reviewPin,invocation_artifact_file_sha256:reviewFilePin,
    output_file_sha256:review.final.output_file_sha256,event_inventory_sha256:review.event_inventory_sha256,event_count:review.event_count,
    observation_status:review.status,coverage_gaps:review.coverage_gaps,observed_deviations:review.observed_deviations,
    exact_output_bytes_match_observed_stop:review.exact_output_bytes_match_observed_stop,acceptance,
    reviewer_id:spec.reviewerId,review_record_sha256:spec.reviewRecordPin,retained_inventory_recomputed:true,
    actual_project_path_rechecked_by_coordinator:false,reviewed_tool_names_rechecked_by_coordinator:false,
    original_business_artifact_bytes_checked_by_coordinator:false,automatic_grade_performed:false,
    includes_private_instruction_text:false,includes_raw_observation_events:false,...falseFlags()},'return_sha256');
  budget(result);return result;
}
export async function makeCaseReturn(inputs,spec,confirmed){return makeReturnInBasis(await inspectCaseBasis(inputs),spec,confirmed);}
export async function verifyCaseReturn(returned,expected,inputs,spec){
  await verify(returned,expected,RETURN,'return_sha256');
  need(equal(returned,await makeCaseReturn(inputs,spec,true)),'Retained case return differs from reconstructed evidence.');
  return returned;
}
/* Report construction consumes original evidence specs, not merely self-sealed returns.
 * Missing cases remain in the denominator; duplicate captures and blind items fail closed.
 * Only opaque return pins and summaries are retained in the report.
 */
export async function makeCaseReport(inputs,entries,confirmed){
  need(confirmed===true,'Explicit full frozen case reconciliation required.');
  const basis=await inspectCaseBasis(inputs);
  need(Array.isArray(entries)&&entries.length<=basis.roster.case_count,'Case evidence exceeds frozen population.');
  const seen=new Map(),plans=new Set(),captures=new Set(),blind=new Set();
  for(const e of entries){
    exact(e,['returned','returnPin','spec'],'original returned case and evidence');
    await verify(e.returned,e.returnPin,RETURN,'return_sha256');
    const r=await makeReturnInBasis(basis,e.spec,true);
    need(equal(r,e.returned),'Case return not reproduced from original evidence.');
    const capture=e.spec.preparation.observation_plan.capture_id;
    need(!seen.has(r.case_id)&&!plans.has(r.observation_plan_sha256)&&!captures.has(capture),'Duplicate case or observation capture.');
    if(r.acceptance){
      const k=r.acceptance.packet_sha256+'|'+r.acceptance.blind_id;
      need(!blind.has(k),'Same blind review item reused across cases.');blind.add(k);
    }
    seen.set(r.case_id,r);plans.add(r.observation_plan_sha256);captures.add(capture);
  }
  const rows=basis.roster.cases.map(c=>{
    const r=seen.get(c.case_id);
    return {case_id:c.case_id,skill_name:c.skill_name,case_type:c.case_type,return_sha256:r?.return_sha256??null,
      observation_status:r?.observation_status??'not_returned',
      independent_grade_disposition:r?.acceptance?.grade_disposition??'not_returned',
      source_evidence_status:r?.acceptance?.source_evidence_status??null};
  });
  const result=await seal(REPORT,{roster_sha256:basis.roster.roster_sha256,project_id:basis.roster.project_id,
    case_count:rows.length,returned_case_count:seen.size,missing_case_count:rows.length-seen.size,rows,
    observation_counts:Object.fromEntries(['not_returned','consistent_retained_observations','incomplete_observation','observed_deviations'].map(k=>[k,rows.filter(r=>r.observation_status===k).length])),
    independent_reviewed_case_count:rows.filter(r=>r.independent_grade_disposition==='reviewed').length,
    source_inspection_case_count:rows.filter(r=>r.source_evidence_status!==null).length,
    all_returns_recomputed:true,includes_private_instruction_text:false,includes_raw_observation_events:false,
    automatic_grade_performed:false,...falseFlags()},'report_sha256');
  budget(result);return result;
}
export async function verifyCaseReport(report,expected,inputs,entries){
  await verify(report,expected,REPORT,'report_sha256');
  need(equal(report,await makeCaseReport(inputs,entries,true)),'Retained full case report differs from original evidence.');
  return report;
}
