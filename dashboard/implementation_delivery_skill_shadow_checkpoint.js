/* Portable private evidence records for resuming a local shadow review.
 * The minimized report alone is insufficient to reconstruct any return.
 * Keep independent pins and original evidence; export is never sharing consent.
 */
import {canonical,digest,exact,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as C from './implementation_delivery_skill_shadow_return.js';
import {parseStrictJson} from './implementation_delivery_operator.js';

export const ENVELOPE='openworkgraph.native-skill-shadow-case-private-evidence.v1';
export const CHECKPOINT='openworkgraph.native-skill-shadow-case-evidence-checkpoint.v1';
// Keep exported JSON (including the trailing newline) inside the existing
// bounded local JSON reader's 8 MiB limit. Do not truncate a large capture.
export const MAX_ENVELOPE_BYTES=8*1024*1024-1;
export const MAX_RETAINED_BYTES=64*1024*1024;
const enc=new TextEncoder();
const flags=()=>({execution_authorized:false,external_sharing_authorized:false,
  business_outcome_verified:false,private_original_artifacts_included:false,
  raw_hook_payloads_included:false,original_private_project_bundle_included:false});
function clone(v){return JSON.parse(canonical(v));}
function bytes(v){return enc.encode(canonical(v)).byteLength;}
function bounded(v){need(bytes(v)<=MAX_ENVELOPE_BYTES,'Private case evidence exceeds the portable local file budget.');}
function basisFields(inputs){
  return {roster_sha256:inputs.rosterPin,shadow_design_handoff_sha256:inputs.handoffPin,
    project_id:inputs.roster.project_id,bundle_sha256:inputs.bundlePin,collection_handoff_sha256:inputs.collectionPin,
    following_audit_sha256:inputs.auditPin};
}
function orderedEntries(inputs,entries){
  need(Array.isArray(entries)&&entries.length<=inputs.roster.case_count,'Invalid retained case population.');
  const by=index(entries,e=>e.returned.case_id,'retained case');
  for(const id of by.keys())need(inputs.roster.cases.some(c=>c.case_id===id),'Retained case outside frozen roster.');
  return inputs.roster.cases.filter(c=>by.has(c.case_id)).map(c=>by.get(c.case_id));
}
export function retainedEvidenceBytes(entries){
  need(Array.isArray(entries),'Invalid retained evidence population.');
  let total=0;
  for(const e of entries){total+=bytes(e);need(total<=MAX_RETAINED_BYTES,'Retained local evidence budget exceeded.');}
  return total;
}
async function envelopeDocument(inputs,entry){
  exact(entry,['returned','returnPin','spec'],'original returned case and evidence');
  const r=entry.returned;
  const result=await seal(ENVELOPE,{...basisFields(inputs),case_id:r.case_id,skill_name:r.skill_name,
    case_return_sha256:entry.returnPin,preparation_sha256:r.preparation_sha256,observation_bundle_sha256:r.observation_bundle_sha256,
    observation_review_sha256:r.observation_review_sha256,invocation_artifact_file_sha256:r.invocation_artifact_file_sha256,
    contains_sensitive_minimized_observation_events:true,
    may_contain_private_blind_reference_descriptions:entry.spec.acceptance!==null,
    original_evidence:clone(entry),...flags()},'envelope_sha256');
  bounded(result);parseStrictJson(canonical(result));return result;
}
export async function makeCaseEvidenceEnvelope(inputs,entry,confirmed){
  need(confirmed===true,'Explicit sensitive private evidence export required.');
  bounded(entry);
  await C.verifyCaseReturn(entry.returned,entry.returnPin,inputs,entry.spec);
  return envelopeDocument(inputs,entry);
}
export async function inspectCaseEvidenceEnvelope(inputs,envelope,expected){
  bounded(envelope);await verify(envelope,expected,ENVELOPE,'envelope_sha256');
  const rebuilt=await makeCaseEvidenceEnvelope(inputs,envelope.original_evidence,true);
  need(equal(envelope,rebuilt),'Exact private case evidence differs from the original case or roster.');
  return clone(rebuilt.original_evidence);
}
async function checkpointDocument(inputs,entries,report,reportPin){
  const ordered=orderedEntries(inputs,entries),by=index(ordered,e=>e.returned.case_id,'retained case');
  const envelopes=[];
  let total=0;
  for(const e of ordered){const envelope=await envelopeDocument(inputs,e);total+=bytes(envelope)+1;
    need(total<=MAX_RETAINED_BYTES,'Portable case evidence population exceeds restore budget.');envelopes.push(envelope);}
  const envBy=index(envelopes,e=>e.case_id,'case evidence envelope');
  const rows=inputs.roster.cases.map(c=>{
    const e=by.get(c.case_id),envelope=envBy.get(c.case_id);
    return {case_id:c.case_id,skill_name:c.skill_name,case_type:c.case_type,
      evidence_envelope_sha256:envelope?.envelope_sha256??null,case_return_sha256:e?.returnPin??null,
      observation_plan_sha256:e?.returned.observation_plan_sha256??null,
      observation_bundle_sha256:e?.returned.observation_bundle_sha256??null,
      observation_review_sha256:e?.returned.observation_review_sha256??null};
  });
  const result=await seal(CHECKPOINT,{...basisFields(inputs),case_report_sha256:reportPin,
    case_count:rows.length,retained_case_count:ordered.length,missing_case_count:rows.length-ordered.length,
    rows,contains_sensitive_case_references:true,contains_sensitive_minimized_observation_events:false,
    may_contain_private_blind_reference_descriptions:false,restore_requires_original_envelopes:true,
    ...flags()},'checkpoint_sha256');
  bounded(result);return {checkpoint:result,envelopes};
}
export async function makeEvidenceCheckpoint(inputs,entries,report,reportPin,confirmed){
  need(confirmed===true,'Explicit private evidence checkpoint export required.');
  retainedEvidenceBytes(entries);
  await C.verifyCaseReport(report,reportPin,inputs,entries);
  return checkpointDocument(inputs,entries,report,reportPin);
}
/* Standalone shape inspection is deliberately insufficient to restore a
 * report. It allows a receiver to see which independent files are missing.
 * Every case envelope must still be reconstructed from original evidence.
 */
export async function inspectCheckpointIndex(inputs,checkpoint,expected){
  bounded(checkpoint);await verify(checkpoint,expected,CHECKPOINT,'checkpoint_sha256');
  await C.inspectCaseBasis(inputs);
  const fields=basisFields(inputs);
  exact(checkpoint,['format',...Object.keys(fields),'case_report_sha256','case_count','retained_case_count',
    'missing_case_count','rows','contains_sensitive_case_references','contains_sensitive_minimized_observation_events',
    'may_contain_private_blind_reference_descriptions','restore_requires_original_envelopes',...Object.keys(flags()),'checkpoint_sha256'],'private evidence checkpoint index');
  for(const [k,v] of Object.entries(fields))need(checkpoint[k]===v,'Checkpoint belongs to another reviewed roster or audit.');
  for(const k of Object.keys(flags()))need(checkpoint[k]===false,'Unexpected evidence checkpoint authority assertion.');
  need(checkpoint.contains_sensitive_case_references===true&&checkpoint.contains_sensitive_minimized_observation_events===false&&
    checkpoint.may_contain_private_blind_reference_descriptions===false&&checkpoint.restore_requires_original_envelopes===true,
    'Unexpected checkpoint privacy declarations.');
  pin(checkpoint.case_report_sha256);
  need(Array.isArray(checkpoint.rows)&&checkpoint.rows.length===inputs.roster.case_count&&checkpoint.case_count===checkpoint.rows.length,
    'Checkpoint denominator differs from exact roster.');
  const fields2=['evidence_envelope_sha256','case_return_sha256','observation_plan_sha256','observation_bundle_sha256','observation_review_sha256'];
  const unique=new Map(fields2.map(k=>[k,new Set()]));let retained=0;
  for(const [i,row] of checkpoint.rows.entries()){
    exact(row,['case_id','skill_name','case_type',...fields2],'checkpoint case reference');
    const c=inputs.roster.cases[i];
    need(row.case_id===c.case_id&&row.skill_name===c.skill_name&&row.case_type===c.case_type,'Checkpoint case population differs.');
    if(row.evidence_envelope_sha256===null)need(fields2.every(k=>row[k]===null),'Missing case cannot assert evidence pins.');
    else{
      retained++;
      for(const k of fields2){pin(row[k],k);need(!unique.get(k).has(row[k]),'Duplicate case evidence pin in checkpoint.');unique.get(k).add(row[k]);}
    }
  }
  need(checkpoint.retained_case_count===retained&&checkpoint.missing_case_count===checkpoint.case_count-retained,
    'Checkpoint retained and missing counts differ.');
  return checkpoint;
}
export async function restoreEvidenceCheckpoint(inputs,checkpoint,expected,selected,confirmed){
  need(confirmed===true,'Explicit exact private evidence checkpoint restoration required.');
  await inspectCheckpointIndex(inputs,checkpoint,expected);
  need(Array.isArray(selected)&&selected.length===checkpoint.retained_case_count,'Restore every exact retained case envelope.');
  const by=index(selected,e=>e.envelope.case_id,'selected case evidence envelope'),entries=[];
  let total=0;
  for(const row of checkpoint.rows){
    if(row.evidence_envelope_sha256===null){need(!by.has(row.case_id),'Unexpected evidence for a checkpoint missing case.');continue;}
    const choice=by.get(row.case_id);need(choice,'Missing original private case evidence envelope.');
    exact(choice,['envelope','envelopePin'],'selected original envelope and pin');
    need(choice.envelopePin===row.evidence_envelope_sha256,'Independent envelope pin differs from checkpoint.');
    bounded(choice.envelope);total+=bytes(choice.envelope);
    need(total<=MAX_RETAINED_BYTES,'Selected private envelope population exceeds budget.');
    const entry=await inspectCaseEvidenceEnvelope(inputs,choice.envelope,choice.envelopePin);
    need(entry.returnPin===row.case_return_sha256&&entry.returned.observation_plan_sha256===row.observation_plan_sha256&&
      entry.returned.observation_bundle_sha256===row.observation_bundle_sha256&&entry.returned.observation_review_sha256===row.observation_review_sha256,
      'Original case evidence differs from checkpoint row.');
    entries.push(entry);
  }
  retainedEvidenceBytes(entries);
  const report=await C.makeCaseReport(inputs,entries,true);
  need(report.report_sha256===checkpoint.case_report_sha256,'Recomputed exact restored case report differs.');
  const rebuilt=await checkpointDocument(inputs,entries,report,report.report_sha256);
  need(equal(checkpoint,rebuilt.checkpoint),'Exact restored checkpoint differs.');
  return {entries,report,checkpoint:rebuilt.checkpoint};
}
/* For a single-case import into a current session, refuse silent replacement.
 * The separate replace path must name the exact currently retained return pin.
 * A caller may also use this function to preserve the original before editing.
 */
export async function mergeCaseEvidence(inputs,current,envelope,expected,replaceReturnPin,confirmed){
  need(confirmed===true,'Explicit private case evidence import required.');
  const ordered=orderedEntries(inputs,current),entry=await inspectCaseEvidenceEnvelope(inputs,envelope,expected);
  const by=index(ordered,e=>e.returned.case_id,'current retained case'),prior=by.get(entry.returned.case_id);
  if(prior){
    if(prior.returnPin===entry.returnPin){
      need(equal(prior,entry)&&replaceReturnPin===null,'Repeated case evidence differs or supplies unexpected replacement pin.');
    }else{
      pin(replaceReturnPin,'explicit current case return to replace');
      need(replaceReturnPin===prior.returnPin,'Current case evidence changed before selected replacement.');
    }
  }else need(replaceReturnPin===null,'Replacement pin without current retained case.');
  by.set(entry.returned.case_id,entry);
  const next=orderedEntries(inputs,[...by.values()]);
  retainedEvidenceBytes(next);
  const report=await C.makeCaseReport(inputs,next,true);
  return {entries:next,report,restored_case_id:entry.returned.case_id,
    replaced_return_sha256:prior&&prior.returnPin!==entry.returnPin?prior.returnPin:null};
}
