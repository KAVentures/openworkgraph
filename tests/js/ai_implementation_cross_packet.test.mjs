import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_cross_packet.js';

import * as W from '../../dashboard/ai_implementation_cross_packet_workspace.js';
import * as A from '../../dashboard/ai_implementation_cross_packet_advice.js';

import * as G from '../../dashboard/ai_implementation_cross_packet_registration.js';

export function crossPacketCases(C,assert,W,A,G){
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
 const workspaceFlags={...flags,contains_private_original_checkpoints:true,original_checkpoint_texts_preserved:true,retained_inventory_replayed:true,
  local_private_retention_required:true,current_portfolio_snapshot_retained:false,current_portfolio_snapshot_restored:false,
  current_saved_idea_revisions_verified:false,editor_selection_restored:false,planning_write_preview_restored:false,final_confirmation_restored:false,
  credentials_scanned_or_redacted:false};
 const workspaceInputs={items,inventory_sha256:inv.inventory_sha256,worklist_json:JSON.stringify(spec),comparison_sha256:comparison.comparison_sha256};
 const workspace={...workspaceFlags,format:'openworkgraph.implementation-cross-packet-private-workspace.v1',inputs:workspaceInputs,
  retained_stage:'reviewed_comparison',retained_comparison_replayed:true,workspace_sha256:p('a')};
 const workspaceRaw=JSON.stringify(workspace);
 const workspaceResponse={format:'openworkgraph.implementation-cross-packet-workspace-response.v1',operation:'workspace-create',
  workspace_sha256:workspace.workspace_sha256,workspace_json:workspaceRaw,retained_stage:workspace.retained_stage,
  execution_authorized:false,portfolio_written:false,external_model_invoked:false,external_sharing_authorized:false,
  current_portfolio_snapshot_restored:false,editor_selection_restored:false,final_confirmation_restored:false};
 const workspaceReplay={...workspaceResponse,operation:'workspace-restore',inventory_json:JSON.stringify(inv),comparison_json:JSON.stringify(comparison)};
 const scope={currency:'SEK',review_focus:'Review hypothetical cross-department opportunities',candidate_dispositions:rows.slice(0,3).map((r,i)=>({
  candidate_id:r.candidate_id,proposal_disposition:i===0?'include_original_proposal':'summary_only'}))};
 const contextFields=['candidate_id','department_label','packet_sha256','proposal_sha256','structural_review_sha256',
  'human_entered_title','status','duplicate_of_candidate_id','source_count','selected_event_occurrence_count','distinct_scoped_cited_event_count',
  'selected_run_occurrence_count','uncited_run_occurrence_count','coverage_gap_counts','declared_execution_environments','unresolved_question_count','approval_requirement_count'];
 const adviceHandoff={...flags,format:'openworkgraph.implementation-cross-packet-advice-handoff.v1',handoff_sha256:p('b'),
  inventory_sha256:inv.inventory_sha256,scope,candidate_count:4,distinct_candidate_count:3,
  candidate_rows:rows.map((r,i)=>({...Object.fromEntries(contextFields.map(k=>[k,r[k]])),
   proposal_disposition:i===0?'include_original_proposal':i===3?'exact_duplicate_not_included':'summary_only',
   original_proposal_json:i===0?a.draft.proposal:null})),pairwise_reference_overlap:pairs,original_proposal_count:1,
  original_capture_payloads_included:false,original_private_checkpoint_texts_included:false,saved_portfolio_details_included:false,
  credentials_scanned_or_redacted:false,human_titles_labels_and_proposals_may_be_sensitive:true,human_review_required:true,
  candidate_assumptions_are_hypothetical_until_reviewed:true,combined_portfolio_savings_permitted:false,
  output_format:'openworkgraph.implementation-cross-packet-advice.v1',required_range_keys:C.RANGES.map(r=>r[0]),
  allowed_feasibility:['plausible','needs_review','blocked','unknown'],allowed_risk:['low','medium','high','unknown'],guidance:'Return only the exact hypothetical draft.'};
 const adviceOuter=(v,op,pin)=>({...outer(v,op,pin),format:'openworkgraph.implementation-cross-packet-workspace-response.v1'});
 const adviceResponse=adviceOuter(adviceHandoff,'advice-prepare',adviceHandoff.handoff_sha256);
 const returnedAdvice={format:adviceHandoff.output_format,handoff_sha256:adviceHandoff.handoff_sha256,inventory_sha256:inv.inventory_sha256,
  currency:'SEK',author_model:'unknown',candidate_rows:rows.slice(0,3).map((r,i)=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,
   assessment:i===0?assessment(null,'low',['exception']):null,hypotheses:i===0?['Potential dependency']:[],
   missing_information:i===0?['What is the actual case volume?']:[]}))};
 const adviceRaw=JSON.stringify(returnedAdvice);
 const draft={...work,candidates:returnedAdvice.candidate_rows.map(r=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,assessment:r.assessment}))};
 const adviceReview={...flags,format:'openworkgraph.implementation-cross-packet-advice-review.v1',advice_review_sha256:p('d'),
  inventory_sha256:inv.inventory_sha256,handoff_sha256:adviceHandoff.handoff_sha256,advice_sha256:p('e'),
  declared_author_model:'unknown',currency:'SEK',candidate_count:3,assessment_suggested_count:1,hypothetical_range_count:5,missing_information_count:1,
  candidate_rows:returnedAdvice.candidate_rows.map((r,i)=>({candidate_id:r.candidate_id,proposal_sha256:r.proposal_sha256,
   assessment_suggested:i===0,hypotheses:r.hypotheses,missing_information:r.missing_information,hypothesis_count:r.hypotheses.length,
   missing_information_count:r.missing_information.length,human_assumption_review_required:true,hypothetical_range_count:i===0?5:0,unknown_range_count:i===0?1:6})),
  draft_worklist:draft,draft_worklist_sha256:p('f'),structural_review_only:true,advice_is_untrusted_hypothesis:true,
  human_reviewed_assumptions:false,ordinary_comparison_performed:false,original_advice_not_installed_automatically:true,human_review_required:true};
 const unrecorded={...reconciliation,matched_count:0,mapping_status_counts:{not_recorded:3,exact_duplicate_not_matched_independently:1},
  candidate_rows:reconciliation.candidate_rows.map((r,i)=>({...r,mapping_status:i===3?'exact_duplicate_not_matched_independently':'not_recorded',
   saved_idea:null,matching_saved_lineage_count:0}))};
 const registrationBasis={items,inventory:inv,reconciliation:unrecorded},selectedKeys=['routine','exception'];
 const registrationPreview={...flags,format:'openworkgraph.implementation-cross-packet-registration-preview.v1',registration_preview_sha256:p('a'),
  inventory_sha256:inv.inventory_sha256,reconciliation_sha256:unrecorded.reconciliation_sha256,selected_candidate_count:2,current_saved_idea_count:0,
  portfolio_capacity:1000,remaining_capacity_after_create:998,
  candidate_rows:rows.slice(0,2).map((r,i)=>({candidate_id:r.candidate_id,department_label:r.department_label,packet_sha256:r.packet_sha256,
   proposal_sha256:r.proposal_sha256,structural_review_sha256:r.structural_review_sha256,ordinary_preview_sha256:r.ordinary_preview_sha256,
   human_entered_title:r.human_entered_title,human_entered_description:JSON.parse(items[i].checkpoint_json).draft.description,
   state_on_create:'idea',assessment_on_create:null,planning_on_create:null,execution_authorized:false})),
  atomic_registration_required:true,ordinary_exact_preview_replayed:true,all_selected_lineages_not_recorded:true,unassessed_ideas_only:true,
  original_private_checkpoint_payloads_not_persisted:true,human_review_required:true,planning_assumptions_transferred:false,assessment_transferred:false,approval_transferred:false};
 const registrationResult={format:'openworkgraph.implementation-cross-packet-registration-result.v1',registration_result_sha256:p('b'),
  inventory_sha256:inv.inventory_sha256,reconciliation_sha256:unrecorded.reconciliation_sha256,registration_preview_sha256:registrationPreview.registration_preview_sha256,
  created_count:2,created_rows:registrationPreview.candidate_rows.map((r,i)=>({candidate_id:r.candidate_id,idea_id:'idea_'+String(i+1).repeat(16),
   revision:1,state:'idea',packet_sha256:r.packet_sha256,proposal_sha256:r.proposal_sha256,ordinary_preview_sha256:r.ordinary_preview_sha256,
   assessment:null,planning:null,execution_authorized:false})),all_created_unassessed:true,atomic_registration:true,portfolio_written:true,
  assessment_changed:false,planning_changed:false,approval_changed:false,execution_authorized:false,external_model_invoked:false,
  external_sharing_authorized:false,original_private_checkpoint_payloads_persisted:false};
 return [
  ['atomic registration selects only explicit distinct unrecorded original lineages',()=>{
   assert.deepEqual(G.eligibleRegistration(registrationBasis).map(r=>r.candidate_id),['routine','exception','other']);
   assert.deepEqual(G.eligibleRegistration({items,inventory:inv,reconciliation}).map(r=>r.candidate_id),['exception']);
   const r=G.registrationRequest(registrationBasis,selectedKeys);
   assert.deepEqual(r.selected_candidates,rows.slice(0,2).map(x=>({candidate_id:x.candidate_id,ordinary_preview_sha256:x.ordinary_preview_sha256})));
   assert.throws(()=>G.registrationRequest(registrationBasis,['duplicate']));
   assert.throws(()=>G.registrationRequest(registrationBasis,['routine','routine']));
   assert.throws(()=>G.registrationRequest({items,inventory:inv,reconciliation},['routine']));
  }],
  ['atomic registration preview preserves original titles details pins and capacity',()=>{
   assert.equal(G.inspectPreview(registrationPreview,registrationBasis,selectedKeys,C),registrationPreview);
   for(const patch of [v=>v.candidate_rows[0].human_entered_title='Substituted',v=>v.candidate_rows[1].human_entered_description='Changed',
    v=>v.candidate_rows[0].ordinary_preview_sha256=p('0'),v=>v.candidate_rows[0].assessment_on_create={},
    v=>v.candidate_rows[0].planning_on_create={},v=>v.approval_transferred=true,v=>v.remaining_capacity_after_create=999,
    v=>v.candidate_rows.reverse(),v=>v.portfolio_written=true]){
    const v=clone(registrationPreview);patch(v);assert.throws(()=>G.inspectPreview(v,registrationBasis,selectedKeys,C));
   }
  }],
  ['atomic registration result validates entire population without assessment or execution',()=>{
   assert.equal(G.inspectResult(registrationResult,registrationPreview),registrationResult);
   for(const patch of [v=>v.created_rows.pop(),v=>v.created_rows[0].revision=2,v=>v.created_rows[0].state='approved',
    v=>v.created_rows[0].idea_id=v.created_rows[1].idea_id,v=>v.created_rows[0].proposal_sha256=p('0'),
    v=>v.created_rows[0].planning={},v=>v.atomic_registration=false,v=>v.original_private_checkpoint_payloads_persisted=true]){
    const v=clone(registrationResult);patch(v);assert.throws(()=>G.inspectResult(v,registrationPreview));
   }
  }],
  ['private workspace exact source strings and optional historical comparison replay',()=>{
   assert.deepEqual(W.workspaceInputs({items,inventory:inv,comparison,comparisonPlan:spec},C),workspaceInputs);
   assert.equal(W.createRequest(workspaceInputs,C).confirmed,true);
   assert.equal(W.inspectCreated(workspaceResponse,workspaceInputs,C).value.workspace_sha256,workspace.workspace_sha256);
   const v=W.inspectRestored(workspaceReplay,workspaceRaw,workspace.workspace_sha256,C);
   assert.deepEqual(v.items,items);assert.equal(v.inventory.value.inventory_sha256,inv.inventory_sha256);
   assert.equal(v.comparison.value.comparison_sha256,comparison.comparison_sha256);assert.deepEqual(v.comparisonPlan,spec);
   assert.equal(v.workspace.current_portfolio_snapshot_restored,false);
  }],
  ['private workspace inventory-only replay retains no comparison or write preview',()=>{
   const inputs={...workspaceInputs,worklist_json:null,comparison_sha256:null};
   const v={...workspace,inputs,retained_stage:'reviewed_inventory',retained_comparison_replayed:false};
   const raw=JSON.stringify(v),response={...workspaceReplay,workspace_json:raw,retained_stage:v.retained_stage,comparison_json:null};
   const replay=W.inspectRestored(response,raw,v.workspace_sha256,C);
   assert.equal(replay.comparison,null);assert.equal(replay.comparisonPlan,null);
   assert.equal(replay.workspace.planning_write_preview_restored,false);
   assert.throws(()=>W.inspectRestored({...response,comparison_json:JSON.stringify(comparison)},raw,v.workspace_sha256,C));
  }],
  ['private restore refuses changed authority, incomplete stages and stale exact pins',()=>{
   assert.throws(()=>W.inspectWorkspace(workspaceRaw,p('0'),C));
   for(const flag of ['current_portfolio_snapshot_restored','planning_write_preview_restored','editor_selection_restored','final_confirmation_restored','execution_authorized']){
    const v={...workspace,[flag]:true};assert.throws(()=>W.inspectWorkspace(JSON.stringify(v),v.workspace_sha256,C));
   }
   assert.throws(()=>W.createRequest({...workspaceInputs,worklist_json:null},C));
   assert.throws(()=>W.inspectRestored({...workspaceReplay,comparison_json:null},workspaceRaw,workspace.workspace_sha256,C));
   const changed=clone(workspace);changed.inputs.items[0].checkpoint_json+=' ';
   assert.throws(()=>W.inspectRestored({...workspaceReplay,workspace_json:JSON.stringify(changed)},workspaceRaw,workspace.workspace_sha256,C));
  }],
  ['exact disclosure handoff includes selected proposal text and not source or checkpoint strings',()=>{
   const x=A.inspectHandoff(adviceResponse,items,inv,scope,C);
   assert.equal(x.value.original_proposal_count,1);
   assert.equal(x.value.candidate_rows[0].original_proposal_json,a.draft.proposal);
   assert.equal(x.value.candidate_rows[1].original_proposal_json,null);
   assert.equal(x.value.candidate_rows[3].proposal_disposition,'exact_duplicate_not_included');
   assert.equal(x.raw.includes('checkpoint_json'),false);
   assert.equal(x.raw.includes('original_private_checkpoint_texts_included'),true);
   assert.equal(A.adviceRequest(items,inv,scope,C).confirmed,true);
  }],
  ['scope and disclosure changes fail closed, including extra hidden raw data',()=>{
   for(const patch of [v=>v.original_capture_payloads_included=true,v=>v.candidate_rows[1].original_proposal_json=a.draft.proposal,
    v=>v.candidate_rows[3].proposal_disposition='summary_only',v=>v.candidate_rows[0].checkpoint_json=items[0].checkpoint_json,
    v=>v.pairwise_reference_overlap.pop(),v=>v.original_proposal_count=2]){
    const v=clone(adviceHandoff);patch(v);assert.throws(()=>A.inspectHandoff(adviceOuter(v,'advice-prepare',v.handoff_sha256),items,inv,scope,C));
   }
   assert.throws(()=>A.validateScope({...scope,candidate_dispositions:scope.candidate_dispositions.slice(1)},inv));
   assert.throws(()=>A.validateScope({...scope,currency:'sek'},inv));
  }],
  ['blank returned template retains exact distinct candidates without inferred assumptions',()=>{
   const t=A.returnTemplate(adviceHandoff);
   assert.equal(t.handoff_sha256,adviceHandoff.handoff_sha256);assert.equal(t.candidate_rows.length,3);
   assert.equal(t.candidate_rows.every(r=>r.assessment===null&&r.hypotheses.length===0),true);
   assert.equal(A.inspectAdviceInput(JSON.stringify(t),adviceHandoff,inv,C).draft.confirm_human_reviewed_assumptions,false);
  }],
  ['returned advice retains hypothetical ranges and unknowns, no human review transferred',()=>{
   const v=A.inspectAdviceReview(adviceOuter(adviceReview,'advice-review',adviceReview.advice_review_sha256),adviceRaw,adviceHandoff,inv,C);
   assert.equal(v.value.draft_worklist.confirm_human_reviewed_assumptions,false);assert.equal(v.value.hypothetical_range_count,5);
   assert.equal(v.value.draft_worklist.candidates[0].assessment.ranges.cases_per_month,null);
   assert.equal(v.value.candidate_rows[1].unknown_range_count,6);
   assert.throws(()=>C.planBasis(v.value.draft_worklist,inv));
   const req=A.reviewRequest(items,inv,scope,adviceHandoff,adviceRaw,C);assert.equal(req.advice_json,adviceRaw);
  }],
  ['returned advice rejects extra authority, missing information and cycles',()=>{
   for(const patch of [v=>v.confirm_human_reviewed_assumptions=true,v=>v.candidate_rows.pop(),v=>v.candidate_rows[0].missing_information=[],
    v=>v.candidate_rows[0].assessment.depends_on_candidate_ids=['duplicate'],v=>{v.candidate_rows[1].assessment=assessment(['1','2'],'low',['routine']);v.candidate_rows[1].missing_information=['Need review'];}]){
    const v=clone(returnedAdvice);patch(v);assert.throws(()=>A.inspectAdviceInput(JSON.stringify(v),adviceHandoff,inv,C));
   }
   const v=clone(adviceReview);v.draft_worklist.confirm_human_reviewed_assumptions=true;
   assert.throws(()=>A.inspectAdviceReview(adviceOuter(v,'advice-review',v.advice_review_sha256),adviceRaw,adviceHandoff,inv,C));
  }],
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
for(const [name,fn] of crossPacketCases(C,assert,W,A,G))test(name,fn);
