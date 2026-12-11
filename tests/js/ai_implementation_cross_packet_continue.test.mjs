import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_cross_packet_continue.js';
import * as P from '../../dashboard/ai_implementation_cross_packet.js';

export function continuationCases(C,P,assert){
 const p=x=>x.repeat(64),idea=x=>'idea_'+x.repeat(16);
 const flags=Object.fromEntries(['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
  'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
  'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'].map(k=>[k,false]));
 const proposal=JSON.stringify({format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:p('1'),author_model:'external',
  title:'Proposal',outcome:{text:'Outcome',basis:'proposed',evidence_refs:[]},steps:[],exceptions:[],questions:[],approval_requirements:[],execution_options:[]});
 const checkpoint={format:'openworkgraph.ai-implementation-checkpoint.v1',sources:[' {"original": 1.0} '],packet_sha256:p('1'),max_bytes:524288,
  draft:{proposal,title:'Human reviewed',description:'Original description',preview_sha256:p('4')}};
 const raw=JSON.stringify(checkpoint);
 const row={candidate_id:'routine',status:'distinct_structurally_reviewed',packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),
  ordinary_preview_sha256:p('4'),checkpoint_raw_sha256:p('5'),selected_event_occurrence_count:1,coverage_gap_counts:{source_limit_reached:0,truncated_execution:1,empty_execution:0,unverified_membership:1}};
 const saved={idea_id:idea('a'),revision:3,state:'assessing',has_assessment:true,saved_preview_matches_retained_checkpoint:true,depends_on:[],budget:null};
 const b={items:[{candidate_id:'routine',department_label:'Operations',checkpoint_json:raw}],
  inventory:{inventory_sha256:p('6'),candidate_rows:[row,{...row,candidate_id:'duplicate',status:'exact_packet_proposal_duplicate'}]},
  reconciliation:{inventory_sha256:p('6'),reconciliation_sha256:p('7'),portfolio_lineage_snapshot_sha256:p('8'),
   candidate_rows:[{candidate_id:'routine',mapping_status:'matched',saved_idea:saved},{candidate_id:'duplicate',mapping_status:'exact_duplicate_not_matched_independently',saved_idea:null}]}};
 const selection={...flags,format:'openworkgraph.implementation-cross-packet-selection.v1',selection_sha256:p('9'),
  inventory_sha256:p('6'),candidate_id:'routine',checkpoint_raw_sha256:p('5'),packet_sha256:p('1'),proposal_sha256:p('2'),ordinary_preview_sha256:p('4'),
  ordinary_review_required_again:true,approval_restored:false,no_new_idea_created:true,human_review_required:true};
 const packet={format:'openworkgraph.ai-implementation-packet-preview.v1',packet_sha256:p('1'),source_count:1,max_packet_bytes:524288,event_count:1,
  coverage_gap_count:2,execution_authorized:false,external_model_invoked:false,external_sharing_authorized:false};
 function receipt(purpose){
  const shadow=purpose==='prepare_shadow_draft';
  return {...flags,format:'openworkgraph.implementation-cross-packet-continuation.v1',continuation_sha256:p('a'),
   inventory_sha256:p('6'),reconciliation_sha256:p('7'),portfolio_lineage_snapshot_sha256:p('8'),purpose,candidate_id:'routine',
   packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),ordinary_preview_sha256:p('4'),
   saved_idea_id:saved.idea_id,saved_idea_revision:saved.revision,saved_idea_state:saved.state,
   saved_preview_matches_retained_checkpoint:true,saved_assessment_exists:true,
   shadow_selection:shadow?selection:null,original_shadow_inputs_returned:shadow,shadow_draft_human_review_required:shadow,
   saved_idea_reference_is_navigation_context_only:true,shadow_package_bound_to_saved_idea:false,shadow_draft_written:false,
   ordinary_editor_written:false,saved_assessment_transferred:false,saved_planning_transferred:false,saved_approval_transferred:false,
   new_idea_created:false,current_snapshot_not_future_state:true,human_review_required:true};
 }
 function response(v){
  const shadow=v.purpose==='prepare_shadow_draft';
  return {format:'openworkgraph.implementation-cross-packet-continuation-response.v1',continuation_sha256:v.continuation_sha256,
   receipt_json:JSON.stringify(v),checkpoint_json:shadow?raw:null,packet_preview:shadow?packet:null,
   portfolio_written:false,execution_authorized:false,external_model_invoked:false,external_sharing_authorized:false};
 }
 const clone=v=>JSON.parse(JSON.stringify(v));
 return [
  ['matched saved candidates only, exact original scope request',()=>{
   assert.deepEqual(C.candidates(b).map(x=>x.row.candidate_id),['routine']);
   const req=C.continuationRequest(b,'routine','open_saved_idea');
   assert.equal(req.items[0].checkpoint_json,raw);assert.equal(req.expected_reconciliation_sha256,p('7'));
   assert.equal(req.expected_inventory_sha256,p('6'));assert.equal(req.confirmed,true);
   assert.throws(()=>C.continuationRequest(b,'duplicate','open_saved_idea'));
   assert.throws(()=>C.continuationRequest(b,'routine','deploy'));
  }],
  ['navigation response returns no raw evidence and current exact saved revision',()=>{
   const r=response(receipt('open_saved_idea')),v=C.inspectContinuation(r,b,'routine','open_saved_idea',P);
   assert.equal(v.ideaId,saved.idea_id);assert.equal(v.transfer,null);assert.equal(v.receipt.saved_idea_revision,3);
   assert.throws(()=>C.inspectContinuation({...r,checkpoint_json:raw},b,'routine','open_saved_idea',P));
   assert.throws(()=>C.inspectContinuation({...r,packet_preview:packet},b,'routine','open_saved_idea',P));
  }],
  ['shadow transfer preserves exact source and proposal strings and invokes no authority',()=>{
   const v=C.inspectContinuation(response(receipt('prepare_shadow_draft')),b,'routine','prepare_shadow_draft',P);
   assert.deepEqual(v.transfer,{sources:checkpoint.sources,proposal:checkpoint.draft.proposal});
   assert.equal(v.receipt.shadow_package_bound_to_saved_idea,false);
   assert.equal(v.receipt.saved_approval_transferred,false);
   assert.equal(v.receipt.shadow_draft_human_review_required,true);
  }],
  ['reject stale saved revision, mismatched original preview, unsupported transferred authority',()=>{
   for(const patch of [v=>v.saved_idea_revision=4,v=>v.saved_idea_state='approved',v=>v.saved_idea_id=idea('b'),
    v=>v.ordinary_preview_sha256=p('f'),v=>v.reconciliation_sha256=p('f'),v=>v.shadow_package_bound_to_saved_idea=true,
    v=>v.saved_assessment_transferred=true,v=>v.saved_planning_transferred=true,v=>v.saved_approval_transferred=true,
    v=>v.external_sharing_authorized=true,v=>v.shadow_selection.execution_authorized=true]){
    const v=clone(receipt('prepare_shadow_draft'));patch(v);assert.throws(()=>C.inspectContinuation(response(v),b,'routine','prepare_shadow_draft',P));
   }
  }],
  ['reject modified original evidence or packet and selection substitution',()=>{
   const r=response(receipt('prepare_shadow_draft'));
   const changed=clone(checkpoint);changed.sources[0]=' {"original": 1} ';
   assert.throws(()=>C.inspectContinuation({...r,checkpoint_json:JSON.stringify(changed)},b,'routine','prepare_shadow_draft',P));
   assert.throws(()=>C.inspectContinuation({...r,packet_preview:{...packet,event_count:2}},b,'routine','prepare_shadow_draft',P));
   const v=clone(receipt('prepare_shadow_draft'));v.shadow_selection.checkpoint_raw_sha256=p('f');
   assert.throws(()=>C.inspectContinuation(response(v),b,'routine','prepare_shadow_draft',P));
  }],
  ['different saved preview or rejected idea permits inspection but blocks shadow transfer',()=>{
   for(const patch of [x=>x.saved_preview_matches_retained_checkpoint=false,x=>x.state='rejected']){
    const b2=clone(b);patch(b2.reconciliation.candidate_rows[0].saved_idea);
    assert.equal(C.continuationRequest(b2,'routine','open_saved_idea').purpose,'open_saved_idea');
    assert.throws(()=>C.continuationRequest(b2,'routine','prepare_shadow_draft'));
   }
  }]
 ];
}
for(const [name,fn] of continuationCases(C,P,assert))test(name,fn);
