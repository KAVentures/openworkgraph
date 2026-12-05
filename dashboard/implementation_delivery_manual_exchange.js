/* Portable case exchange for the existing reviewed manual client exercise.
 * Private checkpoint != operator work bundle != reviewer kit. Each role
 * receives only its own purpose-specific artifact. Explicit confirmations
 * are local declarations, not sharing or execution authorization.
 */
import * as m from './implementation_delivery_manual_client.js';
import {canonical,digest,seal,verify,exact,pin,ident,requireValue as need,index,equal} from './implementation_delivery_study.js';

export const CHECKPOINT='openworkgraph.native-shadow-client-private-checkpoint.v1';
export const WORK_BUNDLE='openworkgraph.native-shadow-client-work-bundle.v1';
export const RETURN_BUNDLE='openworkgraph.native-shadow-client-return-bundle.v1';
export const REVIEW_KIT='openworkgraph.native-shadow-client-review-kit.v1';
export const COHORT='openworkgraph.native-shadow-client-private-return-collection.v1';
const MAX_BYTES=16*1024*1024,MAX_ENTRIES=250,MAX_OUTPUT=1024*1024;
const encoder=new TextEncoder();
const clone=x=>JSON.parse(canonical(x));
const sorted=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
function budget(doc){
  need(encoder.encode(canonical(doc)).byteLength<=MAX_BYTES,'Portable manual shadow document exceeds local byte budget.');
}
function checkFalse(doc,keys){
  need(keys.every(k=>doc[k]===false),'Unexpected portable document authority.');
}
function uniqueInputs(inputs){
  exact(inputs,['manifest','packagePin','instructions','roster','rosterPin','profile','cases'],'private exercise source inputs');
  budget(inputs);
  return inputs;
}
export async function makeCheckpoint(inputs,confirmed){
  need(confirmed===true,'Explicit PRIVATE exercise checkpoint retention required.');
  uniqueInputs(inputs);
  const normalized={...clone(inputs),cases:sorted(inputs.cases,c=>c.case_id).map(clone)};
  const {plan}=await m.prepareExercise({...normalized,confirmed:true});
  const checkpoint=await seal(CHECKPOINT,{inputs:normalized,plan,contains_private_case_inputs:true,
    includes_untrusted_captured_data:true,approval_restored:false,execution_authorized:false,
    external_sharing_authorized:false},'checkpoint_sha256');
  budget(checkpoint);return checkpoint;
}
export async function restoreCheckpoint(checkpoint,expected,confirmed){
  need(confirmed===true,'Explicit PRIVATE exercise checkpoint restore required.');
  budget(checkpoint);await verify(checkpoint,expected,CHECKPOINT,'checkpoint_sha256');
  const rebuilt=await makeCheckpoint(checkpoint.inputs,true);
  need(equal(rebuilt,checkpoint),'Private exercise checkpoint differs from exact original sources.');
  return {inputs:clone(checkpoint.inputs),plan:clone(checkpoint.plan),approval_restored:false};
}
export async function makeWorkBundle(checkpoint,checkpointPin,caseId,confirmed){
  need(confirmed===true,'Explicit case-specific operator handoff preparation required.');
  const {inputs,plan}=await restoreCheckpoint(checkpoint,checkpointPin,true);
  const row=inputs.cases.find(c=>c.case_id===caseId);
  need(row,'Selected case absent from private exercise sources.');
  const {work,prompt}=await m.prepareWorkOrder({plan,planPin:plan.exercise_sha256,caseId,
    task:row.task,input:row.input,instructions:inputs.instructions,confirmed:true});
  const bundle=await seal(WORK_BUNDLE,{plan,work,prompt,contains_selected_case_input:true,
    other_case_originals_included:false,reviewer_private_mapping_included:false,
    client_launched:false,execution_authorized:false,external_sharing_authorized:false},'bundle_sha256');
  budget(bundle);return bundle;
}
export async function inspectWorkBundle(bundle,expected){
  budget(bundle);await verify(bundle,expected,WORK_BUNDLE,'bundle_sha256');
  exact(bundle,['format','plan','work','prompt','contains_selected_case_input','other_case_originals_included',
    'reviewer_private_mapping_included','client_launched','execution_authorized','external_sharing_authorized','bundle_sha256'],'case work bundle');
  need(bundle.contains_selected_case_input===true,'Selected case input declaration missing.');
  checkFalse(bundle,['other_case_originals_included','reviewer_private_mapping_included','client_launched','execution_authorized','external_sharing_authorized']);
  const rebuilt=await m.inspectWorkOrder(bundle.work,bundle.work.work_sha256,bundle.plan,bundle.plan.exercise_sha256);
  need(bundle.prompt===rebuilt.prompt,'Exact operator prompt differs.');
  return bundle;
}
export async function makeReturnBundle(bundle,bundlePin,spec,confirmed){
  need(confirmed===true,'Explicit PRIVATE operator return retention required.');
  await inspectWorkBundle(bundle,bundlePin);
  const receipt=await m.recordReturn({plan:bundle.plan,planPin:bundle.plan.exercise_sha256,
    work:bundle.work,workPin:bundle.work.work_sha256,prompt:bundle.prompt,spec,confirmed:true});
  const returned=await seal(RETURN_BUNDLE,{work_bundle:clone(bundle),work_bundle_sha256:bundlePin,
    receipt,output:spec.output,contains_private_case_input:true,contains_operator_transcript:spec.output!==null,
    client_invocation_verified:false,output_origin_verified:false,execution_authorized:false,
    external_sharing_authorized:false},'return_bundle_sha256');
  budget(returned);return returned;
}
export async function inspectReturnBundle(returned,expected){
  budget(returned);await verify(returned,expected,RETURN_BUNDLE,'return_bundle_sha256');
  exact(returned,['format','work_bundle','work_bundle_sha256','receipt','output','contains_private_case_input',
    'contains_operator_transcript','client_invocation_verified','output_origin_verified','execution_authorized',
    'external_sharing_authorized','return_bundle_sha256'],'operator return bundle');
  const b=await inspectWorkBundle(returned.work_bundle,returned.work_bundle_sha256);
  need(returned.contains_private_case_input===true&&returned.contains_operator_transcript===(returned.output!==null),'Private return inventory differs.');
  checkFalse(returned,['client_invocation_verified','output_origin_verified','execution_authorized','external_sharing_authorized']);
  const r=returned.receipt;
  await m.inspectReturn(r,r.return_sha256,{plan:b.plan,planPin:b.plan.exercise_sha256,work:b.work,
    workPin:b.work.work_sha256,prompt:b.prompt,output:returned.output});
  return {work:b.work,work_pin:b.work.work_sha256,prompt:b.prompt,receipt:r,return_pin:r.return_sha256,output:returned.output};
}
export async function entriesFromBundles(plan,planPin,bundles){
  await m.inspectExercise(plan,planPin);
  need(Array.isArray(bundles)&&bundles.length<=MAX_ENTRIES,'Portable operator return inventory exceeds budget.');
  budget(bundles);
  const entries=[];
  for(const item of bundles){
    exact(item,['bundle','bundle_pin'],'independently retained return bundle');
    pin(item.bundle_pin,'return bundle pin');
    need(equal(item.bundle.work_bundle.plan,plan),'Operator return belongs to another exercise.');
    entries.push(await inspectReturnBundle(item.bundle,item.bundle_pin));
  }
  index(entries,e=>e.receipt.attempt_id,'retained operator attempt');
  const counts=new Map();
  for(const e of entries){const c=e.receipt.case_id;counts.set(c,(counts.get(c)||0)+1);need(counts.get(c)<=5,'Too many retained attempts for one case.');}
  return sorted(entries,e=>e.receipt.attempt_id);
}
export async function makeCollection(checkpoint,checkpointPin,bundles,confirmed){
  need(confirmed===true,'Explicit PRIVATE complete return collection retention required.');
  const {plan}=await restoreCheckpoint(checkpoint,checkpointPin,true);
  const entries=await entriesFromBundles(plan,plan.exercise_sha256,bundles);
  const report=await m.reconcileExercise({plan,planPin:plan.exercise_sha256,entries,confirmed:true});
  const result=await seal(COHORT,{checkpoint:clone(checkpoint),checkpoint_sha256:checkpointPin,
    bundles:sorted(bundles,x=>x.bundle.receipt.attempt_id).map(clone),report,
    contains_private_case_inputs:true,contains_private_operator_transcripts:true,
    approval_restored:false,execution_authorized:false,external_sharing_authorized:false},'collection_sha256');
  budget(result);return result;
}
export async function restoreCollection(collection,expected,confirmed){
  need(confirmed===true,'Explicit PRIVATE return collection restore required.');
  budget(collection);await verify(collection,expected,COHORT,'collection_sha256');
  const rebuilt=await makeCollection(collection.checkpoint,collection.checkpoint_sha256,collection.bundles,true);
  need(equal(rebuilt,collection),'Private return collection does not recompute.');
  const {plan}=await restoreCheckpoint(collection.checkpoint,collection.checkpoint_sha256,true);
  return {checkpoint:clone(collection.checkpoint),checkpointPin:collection.checkpoint_sha256,
    bundles:clone(collection.bundles),plan,report:clone(collection.report),approval_restored:false};
}
function normalizedArtifact(item,entry){
  return {review_id:item.review_id,task:entry.work.task,input:entry.work.input,output:entry.output};
}
async function inspectArtifacts(packet,artifacts){
  need(Array.isArray(artifacts)&&artifacts.length===packet.items.length,'Reviewer kit must include every exact review item.');
  const by=index(artifacts,a=>a.review_id,'review artifact');
  for(const i of packet.items){
    const row=by.get(i.review_id);
    exact(row,['review_id','task','input','output'],'reviewer original artifact');
    need(typeof row.task==='string'&&typeof row.input==='string'&&typeof row.output==='string','Missing original review text.');
    need(await m.hashText(row.task)===i.task_sha256&&await m.hashText(row.input)===i.input_sha256&&
      await m.hashText(row.output)===i.output_sha256,'Original reviewer artifact bytes differ.');
    need(encoder.encode(row.output).byteLength<=MAX_OUTPUT&&encoder.encode(row.task).byteLength<=16000&&encoder.encode(row.input).byteLength<=256*1024,'Original review artifact exceeds budget.');
  }
}
export async function makeReviewKit({plan,planPin,entries,packet,packetPin,key,keyPin,confirmed}){
  need(confirmed===true,'Explicit purpose-limited reviewer artifact handoff required.');
  await m.inspectReviewPacket(packet,packetPin);
  await m.validateReviewMapping({plan,planPin,entries,packet,packetPin,key,keyPin});
  const by=index(entries,e=>e.receipt.attempt_id,'retained attempt'),mapping=index(key.mapping,r=>r.review_id,'private mapped review item');
  const artifacts=packet.items.map(i=>normalizedArtifact(i,by.get(mapping.get(i.review_id).attempt_id)));
  await inspectArtifacts(packet,artifacts);
  const kit=await seal(REVIEW_KIT,{packet:clone(packet),packet_sha256:packetPin,
    artifacts,raw_case_inputs_included:true,raw_operator_outputs_included:true,
    private_mapping_included:false,operator_identity_fields_included:false,client_identity_fields_included:false,
    raw_text_identity_leakage_review_required:true,blinding_verified:false,execution_authorized:false,
    external_sharing_authorized:false},'kit_sha256');
  budget(kit);return kit;
}
export async function inspectReviewKit(kit,expected){
  budget(kit);await verify(kit,expected,REVIEW_KIT,'kit_sha256');
  exact(kit,['format','packet','packet_sha256','artifacts','raw_case_inputs_included','raw_operator_outputs_included',
    'private_mapping_included','operator_identity_fields_included','client_identity_fields_included',
    'raw_text_identity_leakage_review_required','blinding_verified','execution_authorized','external_sharing_authorized','kit_sha256'],'reviewer artifact kit');
  need(kit.raw_case_inputs_included===true&&kit.raw_operator_outputs_included===true&&kit.raw_text_identity_leakage_review_required===true,'Reviewer artifact declaration differs.');
  checkFalse(kit,['private_mapping_included','operator_identity_fields_included','client_identity_fields_included',
    'blinding_verified','execution_authorized','external_sharing_authorized']);
  await m.inspectReviewPacket(kit.packet,kit.packet_sha256);await inspectArtifacts(kit.packet,kit.artifacts);
  need(equal(kit.artifacts.map(a=>a.review_id),kit.packet.items.map(i=>i.review_id)),'Reviewer artifacts must follow packet order.');
  return kit;
}
export async function prepareReviewedGrade(kit,kitPin,reviewId,rubric,reviewEvidence,disposition,confirmed){
  need(confirmed===true,'Explicit independent item review required.');
  await inspectReviewKit(kit,kitPin);
  const item=kit.packet.items.find(i=>i.review_id===reviewId);
  need(item,'Unknown exact review item.');
  if(disposition==='unresolved')return {review_id:reviewId,disposition};
  need(['pass','fail'].includes(disposition)&&typeof rubric==='string'&&rubric.trim().length>0&&
    typeof reviewEvidence==='string'&&reviewEvidence.trim().length>0,'Retain exact rubric and independent review evidence.');
  need(encoder.encode(rubric).byteLength<=256*1024&&encoder.encode(reviewEvidence).byteLength<=256*1024,'Review rubric/evidence exceeds local byte budget.');
  need(await m.hashText(rubric)===item.rubric_sha256,'Original rubric bytes differ.');
  return {review_id:reviewId,disposition,rubric_sha256:item.rubric_sha256,
    review_evidence_sha256:await m.hashText(reviewEvidence),task_matches:true,input_matches:true,output_matches:true,rubric_matches:true};
}
