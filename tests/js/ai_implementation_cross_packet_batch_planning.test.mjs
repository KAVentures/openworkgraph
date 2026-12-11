import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_cross_packet_batch_planning.js';
import * as S from '../../dashboard/ai_implementation_cross_packet_planning.js';

export function batchPlanningCases(C,S,assert){
 const p=x=>x.repeat(64),idea=x=>'idea_'+x.repeat(16);
 const flags=Object.fromEntries(['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
  'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
  'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'].map(k=>[k,false]));
 const row=(key,direct=[],transitive=[])=>({candidate_id:key,status:'distinct_structurally_reviewed',assessment:{declared_assessment:{feasibility:'plausible',
  ranges:{one_time_implementation_cost:['100','300']}}},declared_direct_dependency_candidate_ids:direct,declared_transitive_dependency_candidate_ids:transitive});
 const mapping=(key,id,state='idea')=>({candidate_id:key,mapping_status:'matched',saved_idea:{idea_id:idea(id),revision:2,state,budget:null,
  depends_on:key==='routine'?[idea('4')]:[],saved_preview_matches_retained_checkpoint:true}});
 const b={items:[{candidate_id:'routine',department_label:'Operations',checkpoint_json:' exact original '}],inventorySha256:p('1'),worklistJson:' exact reviewed assumptions ',
  comparison:{inventory_sha256:p('1'),comparison_sha256:p('2'),currency:'SEK',
   candidate_rows:[row('routine',['exception'],['exception','other']),row('exception',['other'],['other']),row('other')]},
  reconciliation:{inventory_sha256:p('1'),reconciliation_sha256:p('3'),candidate_rows:[mapping('routine','1'),mapping('exception','2'),mapping('other','3','implemented')]}};
 const selected=[{candidate_id:'routine',budget_estimate:'150.25'},{candidate_id:'exception',budget_estimate:null}];
 function single(key,id,estimate,previous,deps,prereqs,pin){
  const next={...previous,budget:estimate===null?previous.budget:{amount:Number(estimate),currency:'SEK',basis:'estimate'},depends_on:deps,expected_revision:2};
  return {...flags,format:'openworkgraph.implementation-cross-packet-planning-preview.v1',preview_sha256:p(pin),
   inventory_sha256:b.inventorySha256,comparison_sha256:b.comparison.comparison_sha256,reconciliation_sha256:b.reconciliation.reconciliation_sha256,
   candidate_id:key,idea_id:idea(id),idea_state:'idea',prior_idea_revision:2,previous_planning:previous,proposed_planning:next,
   declared_prerequisite_saved_rows:prereqs,added_dependency_idea_ids:deps.filter(x=>!previous.depends_on.includes(x)),budget_estimate_added:estimate!==null,
   requested_budget_estimate_decimal:estimate,existing_unrelated_dependencies_preserved:true,existing_budget_preserved_unless_missing:true,
   existing_owner_team_quarter_preserved:true,assessment_changed:false,approval_changed:false,new_idea_created:false,human_review_required:true};
 }
 const old={owner:'Owner',team:'Team',target_quarter:'2027-Q1',budget:null,depends_on:[idea('4')]};
 const dep={candidate_id:'exception',idea_id:idea('2'),revision:2,state:'idea',direct_dependency:true};
 const other={candidate_id:'other',idea_id:idea('3'),revision:2,state:'implemented',direct_dependency:false};
 const a=single('routine','1','150.25',old,[idea('2'),idea('4')],[dep,other],'4');
 const second=single('exception','2',null,{owner:'',team:'',target_quarter:'',budget:null,depends_on:[]},[idea('3')],[{...other,direct_dependency:true}],'5');
 const edges=[{candidate_id:'routine',prerequisite_candidate_id:'exception',target_selected_for_update:true,disposition:'link_present_after_selected_changes'},
  {candidate_id:'exception',prerequisite_candidate_id:'other',target_selected_for_update:true,disposition:'link_present_after_selected_changes'}];
 const preview={...flags,format:'openworkgraph.implementation-cross-packet-batch-planning-preview.v1',batch_planning_preview_sha256:p('6'),
  inventory_sha256:b.inventorySha256,comparison_sha256:b.comparison.comparison_sha256,reconciliation_sha256:b.reconciliation.reconciliation_sha256,
  current_dependency_graph_sha256:p('7'),proposed_dependency_graph_sha256:p('8'),selected_count:2,selected_updates:selected,planning_previews:[a,second],
  declared_direct_link_review:edges,declared_direct_link_disposition_counts:{link_present_after_selected_changes:2},
  added_dependency_count:2,missing_budget_estimate_count:1,whole_proposed_graph_cycle_checked:true,unselected_candidates_not_updated:true,
  existing_unrelated_dependencies_preserved:true,existing_budget_preserved_unless_missing:true,existing_owner_team_quarter_preserved:true,
  atomic_save_required:true,combined_portfolio_capacity_or_savings:null,assessment_changed:false,approval_changed:false,new_idea_created:false,human_review_required:true};
 const receipt={format:'openworkgraph.implementation-cross-packet-batch-planning-result.v1',batch_planning_result_sha256:p('9'),
  inventory_sha256:preview.inventory_sha256,comparison_sha256:preview.comparison_sha256,reconciliation_sha256:preview.reconciliation_sha256,
  batch_planning_preview_sha256:preview.batch_planning_preview_sha256,saved_dependency_graph_sha256:preview.proposed_dependency_graph_sha256,
  saved_count:2,saved_rows:preview.planning_previews.map(x=>({candidate_id:x.candidate_id,idea_id:x.idea_id,revision:3,state:x.idea_state,
   planning_preview_sha256:x.preview_sha256,added_dependency_idea_ids:x.added_dependency_idea_ids,budget_estimate_added:x.budget_estimate_added,
   assessment_changed:false,approval_changed:false,execution_authorized:false})),
  atomic_save:true,unselected_candidates_updated:false,portfolio_written:true,assessment_changed:false,approval_changed:false,new_idea_created:false,
  execution_authorized:false,external_sharing_authorized:false,deployment_verified:false};
 const clone=x=>JSON.parse(JSON.stringify(x));
 return [
  ['batch request preserves exact original strings and selected order without per-row packet serialization',()=>{
   assert.equal(C.validateChoices(b,selected,S),selected);
   let requests=0;const mocked={...S,planningRequest(...args){requests++;return S.planningRequest(...args);}};
   const q=C.batchRequest(b,selected,mocked);assert.equal(requests,1);
   assert.equal(q.items[0].checkpoint_json,b.items[0].checkpoint_json);assert.equal(q.worklist_json,b.worklistJson);
   assert.deepEqual(q.selected_updates,selected);assert.equal(Object.hasOwn(q,'candidate_id'),false);
   assert.equal(q.expected_reconciliation_sha256,b.reconciliation.reconciliation_sha256);
  }],
  ['reject unknown duplicate ineligible and out-of-range selected rows',()=>{
   for(const x of [[],[selected[0],selected[0]],[{candidate_id:'missing',budget_estimate:null}],
    [{candidate_id:'other',budget_estimate:'150'}],[{...selected[0],budget_estimate:'99'}],[{...selected[0],approval:true}],
    [{...selected[0],budget_estimate:150.25}]])assert.throws(()=>C.batchRequest(b,x,S));
   const stale=clone(b);stale.reconciliation.candidate_rows[2].saved_idea.state='rejected';
   assert.throws(()=>C.batchRequest(stale,selected,S));
  }],
  ['preview checks every ordinary planning row and every declared edge',()=>{
   assert.equal(C.inspectBatchPreview(preview,b,selected,S),preview);
   for(const patch of [v=>v.planning_previews.reverse(),v=>v.planning_previews[1].proposed_planning.depends_on=[],
    v=>v.planning_previews[0].proposed_planning.budget.amount=100,v=>v.selected_updates.reverse(),v=>v.added_dependency_count=1,
    v=>v.missing_budget_estimate_count=2,v=>v.declared_direct_link_review.pop(),v=>v.whole_proposed_graph_cycle_checked=false,
    v=>v.unselected_candidates_not_updated=false,v=>v.combined_portfolio_capacity_or_savings=0,v=>v.portfolio_written=true]){
    const v=clone(preview);patch(v);assert.throws(()=>C.inspectBatchPreview(v,b,selected,S));}
  }],
  ['unselected prerequisite links stay explicitly missing',()=>{
   const q=C.expectedLinkReview(b,[a]);assert.equal(q[0].disposition,'link_present_after_selected_changes');
   assert.deepEqual(q[1],{candidate_id:'exception',prerequisite_candidate_id:'other',target_selected_for_update:false,disposition:'declared_link_not_saved'});
   const v={...preview,selected_count:1,selected_updates:selected.slice(0,1),planning_previews:[a],added_dependency_count:1,
    declared_direct_link_review:q,declared_direct_link_disposition_counts:{link_present_after_selected_changes:1,declared_link_not_saved:1}};
   assert.equal(C.inspectBatchPreview(v,b,selected.slice(0,1),S),v);
  }],
  ['edge review distinguishes unresolved lineage, changed previews and rejected prerequisites',()=>{
   for(const [patch,expected] of [
    [v=>v.reconciliation.candidate_rows[2].mapping_status='not_recorded','unresolved_saved_lineage'],
    [v=>v.reconciliation.candidate_rows[2].saved_idea.saved_preview_matches_retained_checkpoint=false,'saved_preview_differs'],
    [v=>v.reconciliation.candidate_rows[2].saved_idea.state='rejected','prerequisite_rejected']]){
    const v=clone(b);patch(v);assert.equal(C.expectedLinkReview(v,[])[1].disposition,expected);}
  }],
  ['receipt checks every revision and the full graph pin; cannot masquerade as approval',()=>{
   assert.equal(C.inspectBatchSaved(receipt,preview),receipt);
   for(const patch of [v=>v.saved_rows.pop(),v=>v.saved_rows[0].revision=4,v=>v.saved_rows.reverse(),
    v=>v.saved_rows[1].added_dependency_idea_ids=[],v=>v.saved_rows[0].approval_changed=true,
    v=>v.saved_dependency_graph_sha256=p('0'),v=>v.atomic_save=false,v=>v.unselected_candidates_updated=true,
    v=>v.portfolio_written=false,v=>v.execution_authorized=true]){
    const v=clone(receipt);patch(v);assert.throws(()=>C.inspectBatchSaved(v,preview));}
  }]
 ];
}
for(const [name,fn] of batchPlanningCases(C,S,assert))test(name,fn);
