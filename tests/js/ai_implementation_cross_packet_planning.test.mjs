import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_cross_packet_planning.js';

export function planningCases(C,assert){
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
 const old={owner:'Owner',team:'Team',target_quarter:'2027-Q1',budget:null,depends_on:[idea('4')]};
 const preview={...flags,format:'openworkgraph.implementation-cross-packet-planning-preview.v1',preview_sha256:p('4'),
  inventory_sha256:b.inventorySha256,comparison_sha256:b.comparison.comparison_sha256,reconciliation_sha256:b.reconciliation.reconciliation_sha256,
  candidate_id:'routine',idea_id:idea('1'),idea_state:'idea',prior_idea_revision:2,
  previous_planning:old,proposed_planning:{...old,budget:{amount:150.25,currency:'SEK',basis:'estimate'},depends_on:[idea('2'),idea('4')],expected_revision:2},
  declared_prerequisite_saved_rows:[{candidate_id:'exception',idea_id:idea('2'),revision:2,state:'idea',direct_dependency:true},
   {candidate_id:'other',idea_id:idea('3'),revision:2,state:'implemented',direct_dependency:false}],
  added_dependency_idea_ids:[idea('2')],budget_estimate_added:true,requested_budget_estimate_decimal:'150.25',
  existing_unrelated_dependencies_preserved:true,existing_budget_preserved_unless_missing:true,existing_owner_team_quarter_preserved:true,
  assessment_changed:false,approval_changed:false,new_idea_created:false,human_review_required:true};
 const saved={format:'openworkgraph.implementation-cross-packet-planning-saved.v1',preview_sha256:preview.preview_sha256,
  inventory_sha256:preview.inventory_sha256,comparison_sha256:preview.comparison_sha256,reconciliation_sha256:preview.reconciliation_sha256,
  candidate_id:preview.candidate_id,idea_id:preview.idea_id,revision:3,state:'idea',portfolio_written:true,
  assessment_changed:false,approval_changed:false,new_idea_created:false,execution_authorized:false,deployment_verified:false,external_sharing_authorized:false};
 const clone=x=>JSON.parse(JSON.stringify(x));
 return [
  ['only exact matched editable candidates with resolved prerequisites are eligible',()=>{
   assert.deepEqual(C.eligibleRows(b).map(x=>x.row.candidate_id),['routine','exception']);
   for(const patch of [x=>x.reconciliation.candidate_rows[2].saved_idea.state='rejected',x=>x.reconciliation.candidate_rows[2].saved_idea.saved_preview_matches_retained_checkpoint=false,
    x=>x.comparison.candidate_rows[2].assessment=null,x=>x.reconciliation.candidate_rows[2].mapping_status='ambiguous_saved_lineage']){
    const v=clone(b);patch(v);assert.equal(C.eligibleRows(v).some(x=>x.row.candidate_id==='routine'),false);
   }
  }],
  ['request preserves exact checkpoint and scenario strings and reviewed decimal',()=>{
   const r=C.planningRequest(b,'routine','150.25');assert.equal(r.items[0].checkpoint_json,b.items[0].checkpoint_json);
   assert.equal(r.worklist_json,b.worklistJson);assert.equal(r.expected_reconciliation_sha256,b.reconciliation.reconciliation_sha256);
   assert.equal(r.budget_estimate,'150.25');assert.equal(r.confirmed,true);
   assert.throws(()=>C.planningRequest(b,'routine','99'));assert.throws(()=>C.planningRequest(b,'routine','301'));
   assert.throws(()=>C.planningRequest(b,'routine','1e2'));
   assert.throws(()=>C.planningRequest(b,'other','100'));
  }],
  ['existing budget not overwritten and negative-zero bounds remain exact',()=>{
   const v=clone(b);v.reconciliation.candidate_rows[0].saved_idea.budget={amount:200,currency:'SEK',basis:'approved_budget'};
   assert.throws(()=>C.planningRequest(v,'routine','150'));assert.equal(C.planningRequest(v,'routine',null).budget_estimate,null);
   const zero=clone(b);zero.comparison.candidate_rows[0].assessment.declared_assessment.ranges.one_time_implementation_cost=['-0','100'];
   assert.equal(C.planningRequest(zero,'routine','0').budget_estimate,'0');
  }],
  ['preview preserves exact prior metadata, direct dependency and reviewed estimate',()=>{
   assert.equal(C.inspectPreview(preview,b,'routine','150.25'),preview);
   for(const patch of [v=>v.proposed_planning.owner='Changed',v=>v.proposed_planning.team='Changed',v=>v.proposed_planning.target_quarter='2028-Q1',
    v=>v.proposed_planning.depends_on=[idea('2')],v=>v.proposed_planning.depends_on.push(idea('3')),v=>v.proposed_planning.budget.amount=150,
    v=>v.proposed_planning.budget.basis='approved_budget',v=>v.declared_prerequisite_saved_rows[1].revision=4,
    v=>v.prior_idea_revision=3,v=>v.approval_changed=true]){
    const v=clone(preview);patch(v);assert.throws(()=>C.inspectPreview(v,b,'routine','150.25'));
   }
  }],
  ['existing budget preserved without a new estimate',()=>{
   const q=clone(b),v=clone(preview),budget={amount:200,currency:'SEK',basis:'approved_budget'};
   q.reconciliation.candidate_rows[0].saved_idea.budget=budget;v.previous_planning.budget=budget;v.proposed_planning.budget=budget;
   v.requested_budget_estimate_decimal=null;v.budget_estimate_added=false;
   assert.equal(C.inspectPreview(v,q,'routine',null),v);
   v.proposed_planning.budget={...budget,amount:201};assert.throws(()=>C.inspectPreview(v,q,'routine',null));
  }],
  ['saved receipt must be exact one-step revision without approval or assessment change',()=>{
   assert.equal(C.inspectSaved(saved,preview),saved);
   for(const patch of [{revision:4},{state:'approved'},{approval_changed:true},{assessment_changed:true},{portfolio_written:false},
    {idea_id:idea('2')},{preview_sha256:p('0')}])assert.throws(()=>C.inspectSaved({...saved,...patch},preview));
  }]
 ];
}
for(const [name,fn] of planningCases(C,assert))test(name,fn);
