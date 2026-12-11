/* Private revision checkpoint response and replay validation.
 * Exact original source strings are preserved. No approval or model state
 * can be restored. Server recomputes all artifact digests.
 */
import {checkPacketPreview,inspectRefreshResult,exactSourceText} from './ai_implementation_evidence_refresh.js';
const MAX=6*1024*1024,MAX_REQUEST=8*1024*1024,HEX=/^[a-f0-9]{64}$/;
const FORMAT='openworkgraph.ai-implementation-evidence-refresh-private-checkpoint.v1';
const enc=new TextEncoder(),bytes=x=>enc.encode(x).byteLength;
const budgets=[131072,524288,2097152,8388608];
const inputKeys=['original_sources','original_max_bytes','original_packet_sha256','original_proposal_json',
 'original_title','original_description','original_preview_sha256','original_proposal_sha256','fresh_sources','fresh_max_bytes',
 'fresh_packet_sha256','comparison_sha256','authoring','revision'];
const boolFalse=['external_sharing_authorized','external_model_invoked','portfolio_written','approval_restored',
 'execution_authorized','source_authenticity_verified','semantic_correctness_verified','credential_fields_added','credentials_scanned_or_redacted'];
function need(v,m){if(!v)throw Error(m);}
function keys(v,fields){return v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===fields.slice().sort().join('|');}
function nonempty(v,max){return typeof v==='string'&&v.length>0&&bytes(v)<=max;}
function rawSources(v){return Array.isArray(v)&&v.length>=1&&v.length<=8&&v.every(s=>nonempty(s,MAX));}
function validateInputs(v){
 need(keys(v,inputKeys)&&rawSources(v.original_sources)&&rawSources(v.fresh_sources)&&budgets.includes(v.original_max_bytes)&&budgets.includes(v.fresh_max_bytes),
  'Invalid private original/fresh source inventory.');
 for(const k of ['original_packet_sha256','original_preview_sha256','original_proposal_sha256','fresh_packet_sha256','comparison_sha256'])
  need(typeof v[k]==='string'&&HEX.test(v[k]),'Invalid independently retained input digest.');
 need(v.original_packet_sha256!==v.fresh_packet_sha256&&nonempty(v.original_proposal_json,1024*1024)&&
  typeof v.original_title==='string'&&v.original_title.trim()&&v.original_title.length<=200&&typeof v.original_description==='string'&&v.original_description.length<=2000,
  'Invalid original proposal review inputs.');
 if(v.authoring!==null)need(keys(v.authoring,['include_original_evidence','authoring_sha256'])&&
  typeof v.authoring.include_original_evidence==='boolean'&&HEX.test(v.authoring.authoring_sha256),'Invalid retained authoring basis.');
 if(v.revision!==null)need(v.authoring&&keys(v.revision,['revised_proposal_json','revision_sha256','fresh_proposal_sha256','fresh_structural_preview_sha256'])&&
  nonempty(v.revision.revised_proposal_json,1024*1024)&&['revision_sha256','fresh_proposal_sha256','fresh_structural_preview_sha256'].every(k=>HEX.test(v.revision[k])),
  'Invalid retained revision basis.');
 return v;
}
export function inspectPrivateCheckpoint(raw,expected){
 need(nonempty(raw,MAX)&&typeof expected==='string'&&HEX.test(expected),'Choose bounded private checkpoint and independent digest.');
 const v=JSON.parse(raw);
 need(v?.format===FORMAT&&v.checkpoint_sha256===expected&&boolFalse.every(k=>v[k]===false)&&
  v.contains_original_private_evidence===true&&v.contains_fresh_private_evidence===true&&v.contains_original_proposal===true&&
  v.original_ordinary_review_required_on_restore===true&&v.fresh_ordinary_review_required_before_candidate_use===true&&
  v.original_raw_source_texts_preserved===true&&v.fresh_raw_source_texts_preserved===true&&v.local_private_retention_required===true,
  'Unexpected private checkpoint envelope.');
 const x=validateInputs(v.inputs);
 need(v.retained_stage===(x.revision?'reviewed_revision':x.authoring?'authoring':'comparison')&&
  v.contains_returned_proposal===!!x.revision,'Retained checkpoint stage differs.');
 // The local server, not browser JSON reserialization, reconstructs the
 // checkpoint digest from exact original texts and canonical Python values.
 return v;
}
function resultEnvelope(response){
 need(response?.format==='openworkgraph.ai-implementation-evidence-refresh-checkpoint-result.v1'&&
  response.execution_authorized===false&&response.external_sharing_authorized===false&&response.portfolio_written===false&&
  response.approval_restored===false,'Unexpected private checkpoint response.');
 const v=inspectPrivateCheckpoint(response.checkpoint_json,response.checkpoint_sha256);
 need(v.retained_stage===response.retained_stage,'Private checkpoint stage differs.');return v;
}
function sameInputs(a,b){
 return inputKeys.every(k=>{
  if(k==='authoring'||k==='revision')return a[k]===null?b[k]===null:b[k]!==null&&Object.keys(a[k]).every(x=>a[k][x]===b[k][x]);
  if(k.endsWith('_sources'))return Array.isArray(b[k])&&a[k].length===b[k].length&&a[k].every((x,i)=>x===b[k][i]);
  return a[k]===b[k];
 });
}
export function inspectCreatedCheckpoint(response,inputs){
 const v=resultEnvelope(response);validateInputs(inputs);need(sameInputs(v.inputs,inputs),'Private checkpoint inputs changed.');
 return {value:v,raw:response.checkpoint_json};
}
function wrapped(operation,raw,pin,basis,extra={}){
 return {format:'openworkgraph.ai-implementation-evidence-refresh-result.v1',operation,artifact_json:raw,artifact_sha256:pin,
  original_packet_sha256:basis.original_packet_sha256,fresh_packet_sha256:basis.fresh_packet_sha256,
  execution_authorized:false,external_sharing_authorized:false,portfolio_written:false,external_model_invoked:false,...extra};
}
function checkOriginalPreview(p,x){
 need(p?.format==='openworkgraph.ai-opportunity-handoff.v1'&&p.preview_sha256===x.original_preview_sha256&&
  p.lineage?.packet_sha256===x.original_packet_sha256&&p.lineage?.proposal_sha256===x.original_proposal_sha256&&
  p.review?.status==='structural_review_only'&&p.review?.semantic_correctness_verified===false&&
  p.execution_authorized===false&&p.state_on_create==='idea'&&p.assessment_on_create===null,'Original structural preview changed.');
}
export function inspectRestoredCheckpoint(response,originalRaw,expected){
 const original=inspectPrivateCheckpoint(originalRaw,expected),v=resultEnvelope(response);
 need(v.checkpoint_sha256===expected&&sameInputs(v.inputs,original.inputs),'Original independently retained checkpoint changed.');
 const x=v.inputs,basis={original_packet_sha256:x.original_packet_sha256,original_proposal_sha256:x.original_proposal_sha256,
  fresh_packet_sha256:x.fresh_packet_sha256,fresh_max_bytes:x.fresh_max_bytes,fresh_sources:x.fresh_sources,
  expected_comparison_sha256:x.comparison_sha256,expected_authoring_sha256:x.authoring?.authoring_sha256,
  include_original_evidence:x.authoring?.include_original_evidence};
 const old=checkPacketPreview(response.original_packet_preview,x.original_sources.length,x.original_max_bytes);
 const fresh=checkPacketPreview(response.fresh_packet_preview,x.fresh_sources.length,x.fresh_max_bytes);
 need(old.packet_sha256===x.original_packet_sha256&&fresh.packet_sha256===x.fresh_packet_sha256,'Restored packet preview changed.');
 checkOriginalPreview(response.original_structural_preview,x);
 const comparison=inspectRefreshResult(wrapped('compare',response.comparison_json,x.comparison_sha256,basis),'compare',basis);
 let authoring=null,revision=null;
 if(x.authoring){
  authoring=inspectRefreshResult(wrapped('author',response.authoring_json,x.authoring.authoring_sha256,basis),'author',basis);
 }else need(response.authoring_json===null,'Unexpected restored authoring stage.');
 if(x.revision){
  revision=inspectRefreshResult(wrapped('review',response.revision_json,x.revision.revision_sha256,basis,
   {fresh_packet_preview:fresh,fresh_structural_preview:response.fresh_structural_preview}),'review',basis);
  need(revision.fresh_proposal_sha256===x.revision.fresh_proposal_sha256&&
   revision.fresh_structural_preview_sha256===x.revision.fresh_structural_preview_sha256,'Restored candidate structural review changed.');
 }else need(response.revision_json===null&&response.fresh_structural_preview===null,'Unexpected restored revision stage.');
 return {checkpoint:v,raw:response.checkpoint_json,originalPacket:old,freshPacket:fresh,
  comparison:{value:comparison,raw:response.comparison_json},
  authoring:authoring?{value:authoring,raw:response.authoring_json,includeOld:x.authoring.include_original_evidence}:null,
  revision:revision?{value:revision,raw:response.revision_json}:null};
}
export function checkpointRequest(inputs){
 validateInputs(inputs);
 const payload={inputs,confirmed:true};
 need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Private checkpoint request exceeds local budget.');
 return payload;
}
export async function restoreRequest(file,expected){
 const raw=await exactSourceText(file,MAX);
 inspectPrivateCheckpoint(raw,expected);
 const payload={checkpoint_json:raw,expected_checkpoint_sha256:expected,confirmed:true};
 need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Private checkpoint restore exceeds local budget.');
 return {raw,payload};
}
