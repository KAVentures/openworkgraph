import test from 'node:test';
import assert from 'node:assert/strict';
import * as E from '../../dashboard/ai_implementation_evidence_refresh_checkpoint.js';

export function checkpointCases(E,assert){
 const pin=x=>x.repeat(64);
 const inputs={original_sources:[' { "duration": 1.0 } '],original_max_bytes:131072,original_packet_sha256:pin('a'),
  original_proposal_json:' {"x":1} ',original_title:'Review',original_description:'',original_preview_sha256:pin('b'),
  original_proposal_sha256:pin('c'),fresh_sources:['{"duration":2.0}'],fresh_max_bytes:131072,fresh_packet_sha256:pin('d'),
  comparison_sha256:pin('e'),authoring:null,revision:null};
 const envelope={format:'openworkgraph.ai-implementation-evidence-refresh-private-checkpoint.v1',checkpoint_sha256:pin('f'),
  external_sharing_authorized:false,external_model_invoked:false,portfolio_written:false,approval_restored:false,
  execution_authorized:false,source_authenticity_verified:false,semantic_correctness_verified:false,credential_fields_added:false,
  credentials_scanned_or_redacted:false,contains_original_private_evidence:true,contains_fresh_private_evidence:true,contains_original_proposal:true,
  original_ordinary_review_required_on_restore:true,fresh_ordinary_review_required_before_candidate_use:true,original_raw_source_texts_preserved:true,
  fresh_raw_source_texts_preserved:true,local_private_retention_required:true,retained_stage:'comparison',contains_returned_proposal:false,inputs};
 const response={format:'openworkgraph.ai-implementation-evidence-refresh-checkpoint-result.v1',execution_authorized:false,external_sharing_authorized:false,
  portfolio_written:false,approval_restored:false,checkpoint_sha256:envelope.checkpoint_sha256,retained_stage:'comparison',checkpoint_json:JSON.stringify(envelope)};
 const inspect=v=>E.inspectPrivateCheckpoint(JSON.stringify(v),envelope.checkpoint_sha256);
 const authoring={include_original_evidence:false,authoring_sha256:pin('1')};
 const revision={revised_proposal_json:'{"candidate":true}',revision_sha256:pin('2'),fresh_proposal_sha256:pin('3'),fresh_structural_preview_sha256:pin('4')};
 return [
  ['exact text remains unchanged in checkpoint request',()=>{const r=E.checkpointRequest(inputs);assert.equal(r.inputs.original_sources[0],inputs.original_sources[0]);assert.equal(r.confirmed,true);}],
  ['comparison checkpoint validates independent digest',()=>{assert.equal(inspect(envelope).inputs.original_sources[0],inputs.original_sources[0]);assert.throws(()=>E.inspectPrivateCheckpoint(JSON.stringify(envelope),pin('0')));}],
  ['reject restored permission or approval',()=>{for(const key of ['execution_authorized','approval_restored','portfolio_written','external_model_invoked'])assert.throws(()=>inspect({...envelope,[key]:true}));}],
  ['reject same packet, invalid budgets and invalid raw sources',()=>{for(const patch of [{fresh_packet_sha256:inputs.original_packet_sha256},{fresh_max_bytes:5},{fresh_sources:[]},{original_sources:[{}]}])assert.throws(()=>E.checkpointRequest({...inputs,...patch}));}],
  ['validate authoring and candidate stage chain',()=>{assert.equal(inspect({...envelope,inputs:{...inputs,authoring},retained_stage:'authoring'}).retained_stage,'authoring');assert.equal(inspect({...envelope,inputs:{...inputs,authoring,revision},retained_stage:'reviewed_revision',contains_returned_proposal:true}).retained_stage,'reviewed_revision');assert.throws(()=>E.checkpointRequest({...inputs,revision}));assert.throws(()=>inspect({...envelope,inputs:{...inputs,authoring},retained_stage:'comparison'}));}],
  ['refuse extra input fields or altered exact source strings',()=>{assert.throws(()=>E.checkpointRequest({...inputs,approval:true}));assert.throws(()=>E.inspectCreatedCheckpoint(response,{...inputs,original_sources:['{"duration":1}']}));}],
  ['created receipt must match exact inputs and stage',()=>{assert.equal(E.inspectCreatedCheckpoint(response,inputs).raw,response.checkpoint_json);assert.throws(()=>E.inspectCreatedCheckpoint({...response,retained_stage:'authoring'},inputs));assert.throws(()=>E.inspectCreatedCheckpoint({...response,approval_restored:true},inputs));}]
 ];
}
for(const [name,fn] of checkpointCases(E,assert))test(name,fn);
