import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_cross_packet.js';

export function crossPacketCases(C,assert){
 const p=x=>x.repeat(64),enc=new TextEncoder(),size=s=>enc.encode(s).length;
 const flags=Object.fromEntries(['semantic_correctness_verified','source_authenticity_verified','representative_coverage_verified','actual_business_case_identity_verified',
  'actual_workload_independence_verified','actual_cost_verified','realized_savings_verified','feasibility_verified','risk_verified',
  'execution_authorized','deployment_verified','company_approval_granted','portfolio_written','knowledge_written','external_model_invoked','external_sharing_authorized'].map(k=>[k,false]));
 const proposal=(packet,title)=>({format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:packet,author_model:'fixture',
  title,outcome:{text:'Outcome',basis:'inferred',evidence_refs:['b1/execution:'+'a'.repeat(16)+'/event:'+'b'.repeat(16)]},
  steps:[{text:'Review',basis:'proposed',evidence_refs:[]}],exceptions:[],questions:['Policy?'],
  execution_options:[{environment:'human',description:'Candidate only',required_tools:[],evaluation:'Held out',evidence_refs:[]}],approval_requirements:['Review owner']});
 function cp(packet,preview,title){
  return {format:'openworkgraph.ai-implementation-checkpoint.v1',sources:[' {"exact":1.0} '],max_bytes:524288,packet_sha256:packet,
   draft:{proposal:JSON.stringify(proposal(packet,title)),title,description:'Human reviewed',preview_sha256:preview}};
 }
 const a=cp(p('1'),p('2'),'Routine'),b=cp(p('3'),p('4'),'Exception'),d=cp(p('5'),p('6'),'Other');
 const items=[{candidate_id:'routine',department_label:'Operations',checkpoint_json:JSON.stringify(a)},
  {candidate_id:'exception',department_label:'Finance',checkpoint_json:JSON.stringify(b)},
  {candidate_id:'other',department_label:'IT',checkpoint_json:JSON.stringify(d)},
  {candidate_id:'duplicate',department_label:'Another label',checkpoint_json:JSON.stringify(a)}];
 const pins=[p('7'),p('8'),p('9'),p('7')],gaps={source_limit_reached:0,truncated_execution:1,empty_execution:0,unverified_membership:1};
 const rows=items.map((item,i)=>{
  const c=JSON.parse(item.checkpoint_json);return {candidate_id:item.candidate_id,department_label:item.department_label,checkpoint_raw_sha256:p('a'),
   checkpoint_utf8_bytes:size(item.checkpoint_json),packet_sha256:c.packet_sha256,proposal_sha256:pins[i],structural_review_sha256:p('b'),
   ordinary_preview_sha256:c.draft.preview_sha256,human_entered_title:c.draft.title,status:i===3?'exact_packet_proposal_duplicate':'distinct_structurally_reviewed',
   duplicate_of_candidate_id:i===3?'routine':null,source_count:1,selected_event_occurrence_count:1,distinct_scoped_cited_event_count:1,
   selected_run_occurrence_count:1,uncited_run_occurrence_count:0,coverage_gap_counts:gaps,declared_execution_environments:['human'],
   unresolved_question_count:1,approval_requirement_count:1};
 });
 const pairs=[];
 for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++){
  const l=rows[i],r=rows[j],same=l.packet_sha256===r.packet_sha256,overlap=i!==2&&j!==2?1:0;
  pairs.push({left_candidate_id:l.candidate_id,right_candidate_id:r.candidate_id,same_exact_packet:same,
   shared_canonical_source_digest_count:Number(same),shared_reported_execution_reference_count:overlap,
   shared_reported_event_reference_pair_count:overlap,same_selected_payload_set_reference_pair_count:Number(same),
   different_selected_payload_set_reference_pair_count:overlap-Number(same),shared_cited_reported_reference_pair_count:overlap,
   same_cited_payload_set_reference_pair_count:Number(same),different_cited_payload_set_reference_pair_count:overlap-Number(same),
   absence_of_shared_reference_not_independence:true});
 }
 const inv={...flags,format:'openworkgraph.implementation-cross-packet-inventory.v1',inventory_sha256:p('c'),candidate_count:4,distinct_candidate_count:3,
  exact_duplicate_count:1,distinct_packet_count:3,declared_department_count:4,retained_selected_event_occurrence_count:4,candidate_rows:rows,
  pairwise_reference_overlap:pairs,exact_duplicates_retained_not_semantic_deduplication:true,source_occurrence_counts_not_unique_work:true,
  department_labels_are_human_declarations:true,original_checkpoint_payloads_not_attached:true,raw_observed_payloads_included:false,human_review_required:true};
 const work={format:'openworkgraph.implementation-cross-packet-worklist.v1',inventory_sha256:inv.inventory_sha256,currency:'SEK',
  confirm_human_reviewed_assumptions:false,candidates:rows.slice(0,3).map(r=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment:null}))};
 function assessment(cases=['100','100'],risk='low',deps=[],patch={}){
  return {ranges:{cases_per_month:cases,eligible_share:['1','1'],net_human_minutes_saved_per_eligible_case:['60','60'],
   human_capacity_value_per_hour:['100','100'],incremental_operating_cost_per_month:['100','100'],one_time_implementation_cost:['1000','1000'],...patch},
   feasibility:'plausible',risk,depends_on_candidate_ids:deps,basis_note:'Reviewed assumptions'};
 }
 const clone=v=>JSON.parse(JSON.stringify(v));
 const spec={...work,confirm_human_reviewed_assumptions:true,candidates:work.candidates.map((r,i)=>({...r,assessment:i===0?assessment():i===1?assessment(['10','20'],'medium'):assessment(null)}))};
 const aComputed={declared_assessment:spec.candidates[0].assessment,unknown_ranges:[],modeled_net_human_hours_per_month:{low:'100',high:'100'},
  modeled_capacity_value_per_month:{low:'10000',high:'10000'},modeled_capacity_value_less_operating_cost_per_month:{low:'9900',high:'9900'},
  modeled_first_year_capacity_value_less_incremental_costs:{low:'117800',high:'117800'}};
 const bComputed={declared_assessment:spec.candidates[1].assessment,unknown_ranges:[],modeled_net_human_hours_per_month:{low:'10',high:'20'},
  modeled_capacity_value_per_month:{low:'1000',high:'2000'},modeled_capacity_value_less_operating_cost_per_month:{low:'900',high:'1900'},
  modeled_first_year_capacity_value_less_incremental_costs:{low:'9800',high:'21800'}};
 const dComputed={declared_assessment:spec.candidates[2].assessment,unknown_ranges:['cases_per_month'],modeled_net_human_hours_per_month:null,
  modeled_capacity_value_per_month:null,modeled_capacity_value_less_operating_cost_per_month:null,modeled_first_year_capacity_value_less_incremental_costs:null};
 const comparisonRows=rows.map((r,i)=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,packet_sha256:r.packet_sha256,status:r.status,
  duplicate_of_candidate_id:r.duplicate_of_candidate_id,assessment:[aComputed,bComputed,dComputed,null][i],
  declared_direct_dependency_candidate_ids:[],declared_transitive_dependency_candidate_ids:[],
  comparison_eligibility:['comparable_assumption_scenario','comparable_assumption_scenario','incomplete_assumption_ranges','exact_duplicate_not_assessed'][i],
  strict_interval_dominators:i===1?['routine']:[],nondominated_among_comparable_scenarios:i===0?true:i===1?false:null}));
 const comparison={...flags,format:'openworkgraph.implementation-cross-packet-comparison.v1',comparison_sha256:p('d'),inventory_sha256:inv.inventory_sha256,
  planning_input_sha256:p('e'),currency:'SEK',candidate_count:4,distinct_candidate_count:3,assessed_count:3,comparison_eligible_count:2,
  candidate_rows:comparisonRows,eligibility_counts:{comparable_assumption_scenario:2,incomplete_assumption_ranges:1,exact_duplicate_not_assessed:1},
  strict_interval_dominance_pairs:[{dominant_candidate_id:'routine',other_candidate_id:'exception'}],nondominated_candidate_ids:['routine'],
  pairwise_reference_overlap:pairs,combined_portfolio_capacity_or_savings:null,comparison_is_conditional_on_human_assumptions:true,
  risk_is_declared_not_measured:true,released_capacity_is_not_cash_savings:true,no_deployment_recommendation:true,human_review_required:true};
 const saved={idea_id:'idea_'+'a'.repeat(16),revision:2,state:'assessing',budget:null,depends_on:[],has_assessment:false,saved_preview_matches_retained_checkpoint:false};
 const reconciliation={...flags,format:'openworkgraph.implementation-cross-packet-reconciliation.v1',reconciliation_sha256:p('f'),
  inventory_sha256:inv.inventory_sha256,portfolio_lineage_snapshot_sha256:p('1'),candidate_count:4,matched_count:1,
  mapping_status_counts:{matched:1,not_recorded:1,ambiguous_saved_lineage:1,exact_duplicate_not_matched_independently:1},
  candidate_rows:rows.map((r,i)=>({candidate_id:r.candidate_id,packet_sha256:r.packet_sha256,proposal_sha256:r.proposal_sha256,
   mapping_status:['matched','not_recorded','ambiguous_saved_lineage','exact_duplicate_not_matched_independently'][i],saved_idea:i===0?saved:null,
   matching_saved_lineage_count:[1,0,2,1][i]})),live_portfolio_snapshot_not_future_state:true,no_new_idea_created:true,human_review_required:true};
 const selected={...flags,format:'openworkgraph.implementation-cross-packet-selection.v1',selection_sha256:p('2'),inventory_sha256:inv.inventory_sha256,
  candidate_id:'exception',checkpoint_raw_sha256:rows[1].checkpoint_raw_sha256,packet_sha256:rows[1].packet_sha256,
  proposal_sha256:rows[1].proposal_sha256,ordinary_preview_sha256:rows[1].ordinary_preview_sha256,ordinary_review_required_again:true,
  approval_restored:false,no_new_idea_created:true,human_review_required:true};
 const packet={format:'openworkgraph.ai-implementation-packet-preview.v1',packet_sha256:b.packet_sha256,source_count:1,max_packet_bytes:524288,
  event_count:1,coverage_gap_count:2,execution_authorized:false,external_model_invoked:false,external_sharing_authorized:false};
 const selectedResult={value:selected,checkpointRaw:JSON.stringify(b),packet};
 const outer=(v,op,pin)=>({format:'openworkgraph.implementation-cross-packet-response.v1',operation:op,artifact_sha256:pin,
  inventory_sha256:inv.inventory_sha256,artifact_json:JSON.stringify(v),execution_authorized:false,external_sharing_authorized:false,
  portfolio_written:false,external_model_invoked:false});
 return [
  ['exact checkpoint source text and current reviewed basis preserved',()=>{
   assert.equal(C.parseReviewedCheckpoint(items[0].checkpoint_json).sources[0],a.sources[0]);
   const raw=C.fromCurrent({packet:{packet_sha256:a.packet_sha256,max_packet_bytes:a.max_bytes},reviewed:{packetPin:a.packet_sha256,
    pin:a.draft.preview_sha256,proposalPin:pins[0],draft:{...a.draft,sources:a.sources}}});
   assert.deepEqual(JSON.parse(raw),a);
   assert.throws(()=>C.parseReviewedCheckpoint(JSON.stringify({...a,draft:null})));
  }],
  ['reject duplicate candidate IDs, invalid checkpoint lineage or bad department',()=>{
   assert.throws(()=>C.validateItems([items[0],items[0]]));
   assert.throws(()=>C.validateItems([{...items[0],department_label:''}]));
   assert.throws(()=>C.validateItems([{...items[0],checkpoint_json:JSON.stringify({...a,packet_sha256:p('0')})}]));
  }],
  ['intake retains exact duplicates and all pairwise reference denominators',()=>{
   assert.equal(C.inspectInventory(inv,items),inv);
   for(const patch of [v=>v.candidate_rows[3].duplicate_of_candidate_id=null,v=>v.pairwise_reference_overlap.pop(),
    v=>v.pairwise_reference_overlap[0].shared_reported_event_reference_pair_count=2,v=>v.retained_selected_event_occurrence_count=3]){
    const v=clone(inv);patch(v);assert.throws(()=>C.inspectInventory(v,items));}
  }],
  ['response authority and frozen blank worklist validated',()=>{
   assert.equal(C.inspectResponse(outer(inv,'inventory',inv.inventory_sha256),'inventory').value.inventory_sha256,inv.inventory_sha256);
   assert.throws(()=>C.inspectResponse(outer({...inv,execution_authorized:true},'inventory',inv.inventory_sha256),'inventory'));
   assert.equal(C.inspectWorklist(work,inv,'SEK'),work);
   assert.throws(()=>C.inspectWorklist({...work,candidates:work.candidates.slice(1)},inv,'SEK'));
  }],
  ['independent exact rational arithmetic matches ordinary scenario',()=>{
   assert.deepEqual(C.computeAssessment(spec.candidates[0].assessment),aComputed);
   assert.deepEqual(C.computeAssessment(spec.candidates[1].assessment),bComputed);
   assert.deepEqual(C.computeAssessment(spec.candidates[2].assessment),dComputed);
  }],
  ['negative minutes, mixed signs and fractional interval corners preserved',()=>{
   const v=C.computeAssessment(assessment(['1','2'],'low',[],{eligible_share:['0.5','1'],net_human_minutes_saved_per_eligible_case:['-5','7'],
    human_capacity_value_per_hour:['1','2'],incremental_operating_cost_per_month:['0','3'],one_time_implementation_cost:['0','1']}));
   assert.deepEqual(v.modeled_net_human_hours_per_month,{low:'-1/6',high:'7/30'});
   assert.deepEqual(v.modeled_capacity_value_per_month,{low:'-1/3',high:'7/15'});
   assert.deepEqual(v.modeled_first_year_capacity_value_less_incremental_costs,{low:'-41',high:'28/5'});
  }],
  ['unknowns are not zeros and invalid decimal ranges refused',()=>{
   const v=C.computeAssessment(assessment(null));assert.equal(v.modeled_net_human_hours_per_month,null);
   for(const pair of [['2','1'],[1,2],['0.0000001','1'],['-1','1'],['1e2','100']])assert.throws(()=>C.computeAssessment(assessment(pair)));
  }],
  ['dependency closure retains transitive prerequisites and rejects cycles',()=>{
   const s=clone(spec);s.candidates[0].assessment.depends_on_candidate_ids=['exception'];s.candidates[1].assessment.depends_on_candidate_ids=['other'];
   assert.deepEqual(C.planBasis(s,inv).closures.get('routine'),['exception','other']);
   s.candidates[2].assessment.depends_on_candidate_ids=['routine'];assert.throws(()=>C.planBasis(s,inv));
  }],
  ['reordered declarations normalize without losing missing assessment',()=>{
   const s=clone(spec);s.candidates[2].assessment=null;s.candidates.reverse();
   const q=C.planBasis(s,inv);assert.equal(q.normalized.candidates[0].candidate_id,'routine');assert.equal(q.assessments.get('other'),null);
   s.candidates.pop();assert.throws(()=>C.planBasis(s,inv));
  }],
  ['conditional dominance and unassessed duplicates checked exactly',()=>{
   assert.equal(C.inspectComparison(comparison,inv,spec),comparison);
   for(const patch of [v=>v.strict_interval_dominance_pairs=[],v=>v.nondominated_candidate_ids=['routine','exception'],
    v=>v.candidate_rows[0].assessment.modeled_net_human_hours_per_month.low='99',
    v=>v.candidate_rows[3].comparison_eligibility='comparable_assumption_scenario',v=>v.combined_portfolio_capacity_or_savings='999']){
    const v=clone(comparison);patch(v);assert.throws(()=>C.inspectComparison(v,inv,spec));}
  }],
  ['saved portfolio lineage keeps ambiguity and exact preview difference',()=>{
   assert.equal(C.inspectReconciliation(reconciliation,inv),reconciliation);
   assert.throws(()=>C.inspectReconciliation({...reconciliation,matched_count:2},inv));
   const v=clone(reconciliation);v.candidate_rows[2].matching_saved_lineage_count=1;assert.throws(()=>C.inspectReconciliation(v,inv));
  }],
  ['selected checkpoint and ordinary review lineages cannot be substituted',()=>{
   assert.equal(C.inspectSelection(selectedResult,inv,items,'exception').checkpoint.draft.proposal,b.draft.proposal);
   assert.throws(()=>C.inspectSelection({...selectedResult,checkpointRaw:JSON.stringify(a)},inv,items,'exception'));
   assert.throws(()=>C.inspectSelection({...selectedResult,value:{...selected,approval_restored:true}},inv,items,'exception'));
   assert.throws(()=>C.inspectSelection(selectedResult,inv,items,'duplicate'));
  }]
 ];
}
for(const [name,fn] of crossPacketCases(C,assert))test(name,fn);
