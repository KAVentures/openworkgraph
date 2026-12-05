import test from 'node:test';
import assert from 'node:assert/strict';
import * as C from '../../dashboard/ai_implementation_evidence_collection.js';

import * as CP from '../../dashboard/ai_implementation_collection_checkpoint.js';

export function collectionCases(C,assert,CP){
 const p=x=>x.repeat(64),eid='execution:'+'a'.repeat(16),other='execution:'+'b'.repeat(16),event='event:'+'c'.repeat(16);
 const w={window_id:'routine',since:'2026-11-20T10:00:00.000Z',until:'2026-11-20T12:00:00.000Z',purpose:'routine_examples',
  expected_actor:'human',execution_ids:[eid],selection_note:'Explicit sample'};
 const x={...w,window_id:'exception',since:'2026-11-20T11:00:00.000Z',until:'2026-11-20T13:00:00.000Z',purpose:'exception_examples'};
 const spec={scope_label:'Department',selection_note:'Selected work',windows:[w,x]};
 const flags=Object.fromEntries(['source_authenticity_verified','actual_business_case_identity_verified','actual_population_completeness_verified','representative_sample_verified',
  'cross_bundle_membership_verified','actual_actor_identity_verified','actual_cross_actor_handoff_verified','actual_tenant_or_team_coverage_verified',
  'semantic_correctness_verified','execution_authorized','deployment_verified','company_approval_granted','external_model_invoked','external_sharing_authorized',
  'portfolio_written','knowledge_written'].map(k=>[k,false]));
 const plan={...flags,...spec,format:'openworkgraph.implementation-evidence-collection-plan.v1',plan_sha256:p('1'),window_count:2,
  requested_execution_occurrence_count:2,distinct_requested_execution_id_count:1,
  max_events_per_run:100,source_event_limit:25000,max_original_source_bytes:2*1024*1024,max_total_original_source_bytes:8*1024*1024,
  selection_purposes_are_human_declarations:true,no_collection_performed_by_plan:true,
  requested_overlaps:[{left_window_id:'routine',right_window_id:'exception',declared_time_windows_overlap:true,repeated_requested_execution_ids:[eid]}]};
 const source={format:'openworkgraph.workflow-evidence.v1',canonical_evidence_included:true,
  selector:{selection_mode:'explicit_executions',family_selection_is_ground_truth:false,execution_ids:[eid],selected_execution_count:1},
  provenance:{source:'canonical_local_event_store',requested_window:{since:w.since,until:w.until},selected_execution_ids:[eid],source_limit_reached:false},
  executions:[{execution_id:eid,actor_kind:'human'}],canonical_evidence:[{execution_id:eid,observed_event_count:2,returned_event_count:1,
   events_truncated:true,event_membership_verified:false,events:[{event_ref:event,window_title:'Synthetic observed data',duration_seconds:1}]}]};
 const raw=JSON.stringify(source).replace('"duration_seconds":1','"duration_seconds":1.0');
 const enc=new TextEncoder(),rawSize=enc.encode(raw).length;
 const read={window_id:w.window_id,state:'retrieved',source_json:raw,failure_note:null},missing={window_id:x.window_id,state:'request_refused',source_json:null,failure_note:'HTTP 403'};
 const retained={original_source_utf8_bytes:rawSize,original_source_raw_sha256:p('2'),original_source_canonical_sha256:p('3'),
  selected_execution_occurrence_count:1,selected_event_occurrence_count:1,source_limit_reached:false,
  coverage_gap_counts:{source_limit_reached:0,truncated_execution:1,empty_execution:0,unverified_membership:1},
  reported_actor_counts:{human:1,agent:0,unknown:0},actor_mismatch_occurrence_count:0,
  execution_rows:[{execution_id:eid,reported_actor:'human',expected_actor_matches_report:true,observed_event_count:2,returned_event_count:1,
   events_truncated:true,producer_reported_membership_verified:false,events:[{event_ref:event,selected_payload_sha256:p('4')}]}]};
 const windowRows=[{window_id:w.window_id,state:'retrieved',declared_failure_note:null,purpose:w.purpose,expected_actor:w.expected_actor,
  requested_execution_occurrence_count:1,retained_source:retained},{window_id:x.window_id,state:'request_refused',declared_failure_note:missing.failure_note,
  purpose:x.purpose,expected_actor:x.expected_actor,requested_execution_occurrence_count:1,retained_source:null}];
 const count={window_count:2,state_counts:Object.fromEntries(C.STATES.map(k=>[k,Number(['retrieved','request_refused'].includes(k))])),
  requested_execution_occurrence_count:2,retained_execution_occurrence_count:1,retained_event_occurrence_count:1,retained_original_utf8_bytes:rawSize,
  actor_mismatch_occurrence_count:0,coverage_gap_counts:retained.coverage_gap_counts,reported_actor_counts:retained.reported_actor_counts,
  declared_purpose_counts:Object.fromEntries(C.PURPOSES.map(k=>[k,Number([w.purpose,x.purpose].includes(k))]))};
 const overlap={distinct_reported_execution_ids:1,distinct_reported_run_event_reference_pairs:1,repeated_execution_reference_groups:[],
  repeated_run_event_reference_groups:[],repeated_canonical_source_groups:[],repeated_references_are_not_verified_same_work:true,duplicate_occurrences_not_silently_removed:true};
 const report={...flags,format:'openworkgraph.implementation-evidence-collection-report.v1',report_sha256:p('5'),plan_sha256:plan.plan_sha256,
  all_planned_reads_have_disposition:true,missing_or_refused_read_is_not_absent_work:true,raw_observed_payloads_in_report:false,
  report_is_not_atomic_store_snapshot:true,human_review_required:true,window_rows:windowRows,counts:count,overlap};
 const selection={included_window_ids:[w.window_id],omission_note:'Explicitly reviewed missing window',confirm_omissions_reviewed:true,
  confirm_actor_mismatches_reviewed:false,confirm_repeated_references_reviewed:false,max_packet_bytes:524288};
 const packetRaw=JSON.stringify({packet_sha256:p('6'),bundles:[{ref:'b1',source_sha256:p('3')}]});
 const packet={format:'openworkgraph.ai-implementation-packet-preview.v1',packet_sha256:p('6'),source_count:1,max_packet_bytes:524288,
  event_count:1,coverage_gap_count:2,packet_json:packetRaw,packet_bytes:enc.encode(packetRaw).length,execution_authorized:false,external_model_invoked:false,external_sharing_authorized:false};
 const result={...flags,format:'openworkgraph.implementation-evidence-collection-result.v1',selection_sha256:p('7'),plan_sha256:plan.plan_sha256,
  report_sha256:report.report_sha256,packet_sha256:packet.packet_sha256,max_packet_bytes:selection.max_packet_bytes,included_window_ids:[w.window_id],
  omission_note:selection.omission_note,omissions_reviewed_declared:true,actor_mismatches_reviewed_declared:false,repeated_references_reviewed_declared:false,
  all_selected_canonical_event_occurrences_preserved:true,no_silent_sampling_performed:true,ordinary_proposal_review_required:true,human_review_required:true,
  all_planned_windows_included:false,excluded_window_rows:[{window_id:x.window_id,state:missing.state,purpose:x.purpose,requested_execution_occurrence_count:1}],
  included_source_lineage:[{window_id:w.window_id,packet_bundle_ref:'b1',original_source_raw_sha256:p('2'),original_source_canonical_sha256:p('3')}],
  selected_counts:{retained_event_occurrence_count:1}};
 // Extend the same retained fixture with the exact selected denominator.
 Object.assign(result.selected_counts,{requested_execution_occurrence_count:1,retained_execution_occurrence_count:1,
  reported_actor_counts:retained.reported_actor_counts,actor_mismatch_occurrence_count:0,coverage_gap_counts:retained.coverage_gap_counts,
  declared_purpose_counts:Object.fromEntries(C.PURPOSES.map(k=>[k,Number(k===w.purpose)]))});
 result.selected_overlap=overlap;
 packet.instructions='Ordinary exact instructions';
 const omission={omitted_planned_window_count:1,omitted_requested_execution_occurrence_count:1,omitted_retrieved_window_count:0,
  omitted_unretained_window_count:1,omitted_retrieved_execution_occurrence_count:0,omitted_retrieved_event_occurrence_count:0,
  omitted_window_state_counts:Object.fromEntries(C.STATES.map(k=>[k,Number(k===missing.state)])),
  omitted_declared_purpose_counts:Object.fromEntries(C.PURPOSES.map(k=>[k,Number(k===x.purpose)])),
  omitted_purpose_state_cells:[{declared_purpose:x.purpose,read_state:missing.state,window_count:1}],missing_or_omitted_windows_not_absent_work:true};
 const context={...flags,format:'openworkgraph.implementation-evidence-collection-context.v1',context_sha256:p('8'),
  original_collection_plan_sha256:plan.plan_sha256,original_collection_report_sha256:report.report_sha256,
  original_collection_selection_sha256:result.selection_sha256,packet_sha256:packet.packet_sha256,planned_window_count:2,
  planned_requested_execution_occurrence_count:2,retained_window_count_before_selection:1,selected_window_count:1,
  selected_requested_execution_occurrence_count:1,selected_retained_execution_occurrence_count:1,selected_retained_event_occurrence_count:1,
  selected_reported_actor_counts:retained.reported_actor_counts,selected_reported_actor_mismatch_occurrence_count:0,
  selected_coverage_gap_counts:retained.coverage_gap_counts,selected_declared_purpose_counts:result.selected_counts.declared_purpose_counts,
  selected_bundle_context:[{packet_bundle_ref:'b1',declared_purpose:w.purpose,expected_reported_actor:w.expected_actor,
   requested_execution_occurrence_count:1,retained_execution_occurrence_count:1,retained_event_occurrence_count:1,
   reported_actor_counts:retained.reported_actor_counts,reported_actor_mismatch_occurrence_count:0,coverage_gap_counts:retained.coverage_gap_counts,
   producer_reported_source_limit_reached:false}],omitted_scope_summary:omission,
  selected_repeated_reference_summary:{distinct_reported_execution_ids:1,distinct_reported_run_event_reference_pairs:1,
   repeated_reported_execution_reference_group_count:0,repeated_reported_run_event_reference_group_count:0,same_selected_payload_reference_group_count:0,
   different_selected_payload_reference_group_count:0,repeated_reported_execution_occurrence_count:0,repeated_reported_event_occurrence_count:0,
   repeated_reference_does_not_establish_same_business_case:true,occurrences_not_deduplicated:true},
  declared_notes:null,declared_notes_included_by_explicit_selection:false,original_private_plan_and_report_not_attached:true,
  excluded_window_identifiers_not_included_in_structured_fields:true,excluded_execution_identifiers_not_included_in_structured_fields:true,
  excluded_original_payloads_not_attached:true,raw_failure_notes_not_attached:true,selection_note_redaction_verified:false,
  selected_bundle_purpose_is_declaration_only:true,coverage_context_not_citable_observed_evidence:true,human_review_required:true};
 const authored={...flags,format:'openworkgraph.implementation-evidence-collection-authoring.v1',authoring_sha256:p('9'),
  original_collection_plan_sha256:plan.plan_sha256,original_collection_report_sha256:report.report_sha256,original_collection_selection_sha256:result.selection_sha256,
  packet_sha256:packet.packet_sha256,representation:'original',representation_sha256:packet.packet_sha256,packet_json:packet.packet_json,
  packet_utf8_bytes:packet.packet_bytes,instructions:packet.instructions+'\nAdditional context',collection_context:context,collection_context_sha256:context.context_sha256,
  original_evidence_occurrence_count:1,original_evidence_coverage_gap_count:2,original_packet_citations_required:true,no_silent_sampling_performed:true,
  selected_original_payloads_may_contain_sensitive_data:true,context_does_not_authenticate_selected_source:true,token_savings_verified:false,
  model_quality_equivalence_verified:false,human_review_required:true};
 const opts={representation:'original',include_declared_notes:false};
 const cpInputs={plan_json:JSON.stringify(plan),plan_sha256:plan.plan_sha256,reads:[read,missing],report_sha256:report.report_sha256,
  selection:{spec:selection,selection_sha256:result.selection_sha256,packet_sha256:packet.packet_sha256}};
 const cpFlags={contains_private_original_evidence:true,contains_private_declared_notes:true,original_raw_source_texts_preserved:true,
  failure_dispositions_preserved:true,local_private_retention_required:true,credential_fields_added:false,credentials_scanned_or_redacted:false,
  external_sharing_authorized:false,execution_authorized:false,external_model_invoked:false,approval_restored:false,final_editor_selection_restored:false,
  portfolio_written:false,knowledge_written:false,source_authenticity_verified:false,representative_sample_verified:false,fresh_live_read_performed:false};
 const cp={...cpFlags,format:'openworkgraph.implementation-evidence-collection-private-checkpoint.v1',checkpoint_sha256:p('a'),inputs:cpInputs,retained_stage:'selected_packet'};
 const cpRaw=JSON.stringify(cp),cpResponse={format:'openworkgraph.implementation-evidence-collection-checkpoint-response.v1',
  checkpoint_sha256:cp.checkpoint_sha256,checkpoint_json:cpRaw,retained_stage:'selected_packet',external_sharing_authorized:false,execution_authorized:false,
  portfolio_written:false,approval_restored:false,final_editor_selection_restored:false};
 const replay={...cpResponse,plan_json:JSON.stringify(plan),report_json:JSON.stringify(report),receipt_json:JSON.stringify(result),packet_preview:packet};
 const clone=v=>JSON.parse(JSON.stringify(v));
 const outer=(v,op,pin)=>({format:'openworkgraph.implementation-evidence-collection-response.v1',operation:op,artifact_sha256:pin,
  plan_sha256:v.plan_sha256,artifact_json:JSON.stringify(v),execution_authorized:false,external_sharing_authorized:false,external_model_invoked:false,portfolio_written:false});
 function fetchResponse(chunks,status=200){
  return async()=>({ok:status===200,status,body:{getReader:()=>({read:async()=>chunks.length?{done:false,value:chunks.shift()}:{done:true},cancel:async()=>{},releaseLock(){}})}});
 }
 return [
  ['normalizes explicit offset and rejects invalid calendar, offset and range',()=>{
   assert.deepEqual(C.normalizeWindow('2026-11-20T11:00:00+01:00','2026-11-20T13:00:00+01:00'),{since:w.since,until:w.until});
   for(const a of ['2026-02-30T10:00:00Z','2026-11-20T24:00:00Z','2026-11-20T10:00:00+24:00','2026-11-20T10:00:00','2026-11-20T12:00:00Z'])assert.throws(()=>C.normalizeWindow(a,w.until));
  }],
  ['validates exact execution IDs and duplicate retrieval request',()=>{
   assert.deepEqual(C.parseExecutionIds(eid+'\n'+other),[eid,other]);assert.throws(()=>C.parseExecutionIds(eid+' '+eid));
   assert.throws(()=>C.normalizeSpec({...spec,windows:[w,{...w,window_id:'duplicate'}]}));assert.equal(C.inspectPlan(plan,spec),plan);
   assert.throws(()=>C.inspectPlan({...plan,requested_overlaps:[]},spec));
  }],
  ['plan read template never assumes successful reads',()=>{
   assert.equal(C.readTemplate(plan).every(r=>r.state==='not_attempted'&&r.source_json===null),true);
   assert.equal(C.evidenceQuery(w).execution_ids,eid);
   assert.equal(C.evidenceQuery(w).max_events_per_run,'100');
  }],
  ['original response preserves exact numeric representation and coverage',()=>{
   const v=C.inspectOriginal(raw,w);assert.equal(v.rawBytes,rawSize);assert.equal(v.events,1);assert.equal(v.counts.truncated_execution,1);
   assert.equal(v.rows[0].expected_actor_matches_report,true);assert.equal(v.counts.unverified_membership,1);
  }],
  ['rejects substituted window, execution, count or repeated event reference',()=>{
   for(const patch of [v=>v.provenance.requested_window.since=x.since,v=>v.selector.execution_ids=[other],
    v=>v.canonical_evidence[0].returned_event_count=2,v=>{const r=v.canonical_evidence[0];r.events.push(r.events[0]);r.returned_event_count=2;r.events_truncated=false;}]){const v=clone(source);patch(v);assert.throws(()=>C.inspectOriginal(JSON.stringify(v),w));}
  }],
  ['retained report distinguishes missing read from known returned counts',()=>{
   assert.equal(C.inspectReport(report,plan,[read,missing]),report);
   for(const patch of [v=>v.window_rows[1].retained_source=retained,v=>v.counts.retained_event_occurrence_count=2,
    v=>v.window_rows[0].retained_source.execution_rows[0].events[0].event_ref='wrong',v=>v.overlap.distinct_reported_execution_ids=2]){
    const v=clone(report);patch(v);assert.throws(()=>C.inspectReport(v,plan,[read,missing]));}
  }],
  ['selected packet validates frozen order and explicit exclusion denominator',()=>{
   assert.equal(C.inspectSelection(result,packet,plan,report,selection),result);
   for(const patch of [{excluded_window_rows:[]},{all_planned_windows_included:true},{included_window_ids:[x.window_id]},
    {included_source_lineage:[{...result.included_source_lineage[0],original_source_raw_sha256:p('0')}]}])assert.throws(()=>C.inspectSelection({...result,...patch},packet,plan,report,selection));
   assert.throws(()=>C.inspectSelection(result,{...packet,event_count:2},plan,report,selection));
  }],
  ['response rejects inferred authority and wrong operation',()=>{
   assert.equal(C.inspectResponse(outer(plan,'freeze',plan.plan_sha256),'freeze').value.plan_sha256,plan.plan_sha256);
   assert.throws(()=>C.inspectResponse(outer({...plan,representative_sample_verified:true},'freeze',plan.plan_sha256),'freeze'));
   assert.throws(()=>C.inspectResponse(outer(plan,'freeze',plan.plan_sha256),'inspect'));
  }],
  ['navigation candidates are bounded and non-authoritative',()=>{
   const v={format:'openworkgraph.workflow-evidence.v1',authoritative:false,family_grouping_is_navigation_only:true,requested_window:{since:w.since,until:w.until},
    source_limit_reached:true,families_returned:1,families_total:3,families:[{family_is_ground_truth:false,family_key:'fixture',execution_count:2,
     executions:[{execution_id:eid,actor_kind:'human'},{execution_id:eid,actor_kind:'human'}]}]};
   assert.equal(C.inspectCandidates(JSON.stringify(v),w).rows.length,1);
   assert.throws(()=>C.inspectCandidates(JSON.stringify({...v,authoritative:true}),w));
  }],
  ['actual bounded read keeps exact original UTF-8 bytes',async()=>{
   const result=await C.retrieveWindow(w,{fetcher:fetchResponse([enc.encode(raw)]),ready:Promise.resolve()});
   assert.equal(result.state,'retrieved');assert.equal(result.source_json,raw);
  }],
  ['read refusal, wrong response and network failures have separate states',async()=>{
   assert.equal((await C.retrieveWindow(w,{fetcher:fetchResponse([],403),ready:Promise.resolve()})).state,'request_refused');
   assert.equal((await C.retrieveWindow(w,{fetcher:fetchResponse([enc.encode('{}')]),ready:Promise.resolve()})).state,'invalid_response');
   const v=await C.retrieveWindow(w,{fetcher:async()=>{throw Error('private error token');},ready:Promise.resolve()});assert.equal(v.state,'network_error');
   assert.equal(v.failure_note.includes('private error token'),false);
  }],
  ['authoring carries exact selected packet and omitted scope without private note attachment',()=>{
   assert.equal(C.inspectAuthoring(authored,plan,report,result,packet,opts),authored);
   for(const patch of [v=>v.collection_context.omitted_scope_summary.omitted_unretained_window_count=0,v=>v.collection_context.declared_notes={private:'unexpected'},
    v=>v.collection_context.excluded_window_id='private',v=>v.packet_json='{}',v=>v.collection_context.coverage_context_not_citable_observed_evidence=false,
    v=>v.collection_context.selected_bundle_context[0].packet_bundle_ref='b2']){
    const v=clone(authored);patch(v);assert.throws(()=>C.inspectAuthoring(v,plan,report,result,packet,opts));}
   assert.throws(()=>C.inspectAuthoring(authored,plan,report,result,packet,{representation:'original',include_declared_notes:true}));
  }],
  ['private checkpoint preserves exact original raw source and retained stage',()=>{
   assert.equal(CP.checkpointRequest(cpInputs,C).inputs.reads[0].source_json,raw);
   assert.equal(CP.inspectCheckpoint(cpRaw,cp.checkpoint_sha256,C).retained_stage,'selected_packet');
   assert.equal(CP.inspectCreated(cpResponse,cpInputs,C).raw,cpRaw);
   assert.throws(()=>CP.inspectCheckpoint(cpRaw,p('0'),C));
   assert.throws(()=>CP.checkpointRequest({...cpInputs,report_sha256:null},C));
   assert.throws(()=>CP.inspectCreated({...cpResponse,approval_restored:true},cpInputs,C));
  }],
  ['private restore revalidates exact selected receipt and never restores final selection',()=>{
   const v=CP.inspectRestored(replay,cpRaw,cp.checkpoint_sha256,C);
   assert.equal(v.reads[0].source_json,raw);assert.equal(v.reads[1].state,'request_refused');
   assert.equal(v.receipt.packet.packet_sha256,packet.packet_sha256);
   assert.equal(v.checkpoint.final_editor_selection_restored,false);
   assert.throws(()=>CP.inspectRestored({...replay,receipt_json:null},cpRaw,cp.checkpoint_sha256,C));
   assert.throws(()=>CP.inspectRestored({...replay,packet_preview:{...packet,event_count:2}},cpRaw,cp.checkpoint_sha256,C));
  }],
  ['checkpoint rejects authority, missing frozen dispositions and changed exact input strings',()=>{
   for(const patch of [{approval_restored:true},{final_editor_selection_restored:true},{fresh_live_read_performed:true}])
    assert.throws(()=>CP.inspectCheckpoint(JSON.stringify({...cp,...patch}),cp.checkpoint_sha256,C));
   assert.throws(()=>CP.checkpointRequest({...cpInputs,reads:[read]},C));
   assert.throws(()=>CP.inspectCreated(cpResponse,{...cpInputs,reads:[{...read,source_json:raw.replace('1.0','1')},missing]},C));
  }],
  ['oversized response never becomes partial evidence',async()=>{
   const v=await C.retrieveWindow(w,{fetcher:fetchResponse([new Uint8Array(2*1024*1024+1)]),ready:Promise.resolve()});
   assert.equal(v.state,'response_too_large');assert.equal(v.source_json,null);
  }]
 ];
}
for(const [name,fn] of collectionCases(C,assert,CP))test(name,fn);
