import test from 'node:test';
import assert from 'node:assert/strict';
import * as E from '../../dashboard/ai_implementation_evidence_refresh.js';

export function refreshCases({E,assert,makeFile}){
 const p=x=>x.repeat(64),enc=new TextEncoder(),size=s=>enc.encode(s).length;
 const original=p('1'),originalProposal=p('2'),fresh=p('3'),comparison=p('4'),author=p('5'),revision=p('6'),candidate=p('7'),preview=p('8');
 const basis={original_packet_sha256:original,original_proposal_sha256:originalProposal,fresh_packet_sha256:fresh,
  fresh_max_bytes:524288,fresh_sources:['{}'],expected_comparison_sha256:comparison,expected_authoring_sha256:author,include_original_evidence:false};
 const flags=Object.fromEntries(['source_authenticity_verified','actual_cross_bundle_identity_verified','actual_business_case_identity_verified',
  'actual_population_completeness_verified','semantic_correctness_verified','policy_preservation_verified','execution_authorized',
  'deployment_verified','portfolio_written','company_approval_granted','external_model_invoked','external_sharing_authorized',
  'causal_improvement_verified','business_outcomes_verified','savings_verified'].map(k=>[k,false]));
 const packetDoc={format:'openworkgraph.ai-implementation-evidence.v1',packet_sha256:fresh,execution_authorized:false,
  bundles:[{ref:'b1'}],event_count:1,coverage_gaps:[]};
 const packetRaw=JSON.stringify(packetDoc);
 const packet={format:'openworkgraph.ai-implementation-packet-preview.v1',packet_sha256:fresh,source_count:1,
  max_packet_bytes:524288,packet_bytes:size(packetRaw),packet_json:packetRaw,event_count:1,coverage_gap_count:0,
  execution_authorized:false,external_sharing_authorized:false,external_model_invoked:false};
 const comparisonDoc={format:'openworkgraph.ai-implementation-evidence-refresh-comparison.v1',comparison_sha256:comparison,
  fresh_max_bytes:524288,all_selected_occurrences_included:true,packet_local_citations_not_interchangeable:true,
  automatic_reference_translation_performed:false,event_rows:[{state:'unique_reference_changed_observed_payload',original_occurrences:[{ref:'b1/x'}],fresh_occurrences:[{ref:'b1/x'}]}],
  original_coverage:{selected_event_occurrence_count:1},fresh_coverage:{selected_event_occurrence_count:1},
  run_rows:[],bundle_rows:[],original_proposal_citation_rows:[]};
 const proposalRaw=JSON.stringify({format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:original});
 const authorDoc={format:'openworkgraph.ai-implementation-evidence-refresh-authoring.v1',authoring_sha256:author,
  comparison_sha256:comparison,fresh_evidence_is_only_observed_event_citation_source:true,original_evidence_included_by_explicit_selection:false,
  automatic_reference_translation_performed:false,fresh_evidence_json:packetRaw,fresh_evidence_utf8_bytes:size(packetRaw),
  original_proposal_json:proposalRaw,original_proposal_utf8_bytes:size(proposalRaw),original_evidence_json:null,original_evidence_utf8_bytes:0};
 const revisionDoc={format:'openworkgraph.ai-implementation-evidence-refresh-revision.v1',revision_sha256:revision,
  comparison_sha256:comparison,authoring_sha256:author,review_status:'structural_review_only',fresh_ordinary_review_required:true,
  automatic_old_citation_reuse_performed:false,fresh_proposal_sha256:candidate,fresh_structural_preview_sha256:preview,
  fresh_citation_rows:[{fresh_ref:'b1/x'}],fresh_cited_event_count:1,removed_questions:[],removed_approval_requirements:[],changed_non_citation_design_fields:[]};
 const previewDoc={format:'openworkgraph.ai-opportunity-handoff.v1',preview_sha256:preview,lineage:{packet_sha256:fresh,proposal_sha256:candidate},
  review:{status:'structural_review_only',semantic_correctness_verified:false},execution_authorized:false,state_on_create:'idea',assessment_on_create:null};
 function response(operation,changes={},outer={}){
  const [doc,pin]=operation==='compare'?[comparisonDoc,comparison]:operation==='author'?[authorDoc,author]:[revisionDoc,revision];
  return {format:'openworkgraph.ai-implementation-evidence-refresh-result.v1',operation,artifact_sha256:pin,
   artifact_json:JSON.stringify({...doc,...flags,human_review_required:true,original_packet_sha256:original,original_proposal_sha256:originalProposal,fresh_packet_sha256:fresh,...changes}),
   original_packet_sha256:original,fresh_packet_sha256:fresh,execution_authorized:false,external_sharing_authorized:false,
   external_model_invoked:false,portfolio_written:false,...(operation==='review'?{fresh_packet_preview:packet,fresh_structural_preview:previewDoc}:{}),...outer};
 }
 return [
 ['exact UTF-8 input bytes and numeric JSON representations are preserved',async()=>{
  const text='{"duration":1.0,"title":"å 漢字"}\n';
  assert.equal(await E.exactSourceText(makeFile(enc.encode(text))),text);
  await assert.rejects(()=>E.exactSourceText(makeFile(new Uint8Array([0xc3,0x28]))));
  await assert.rejects(()=>E.exactSourceText(makeFile(enc.encode(text)),2));
  await assert.rejects(()=>E.exactSourceText({...makeFile(enc.encode(text)),size:1}));
 }],
 ['fresh packet exact source count, byte length, digest and authority',async()=>{
  assert.equal(E.checkPacketPreview(packet,1,524288),packet);
  for(const x of [{...packet,packet_bytes:1},{...packet,source_count:2},{...packet,external_model_invoked:true},
   {...packet,execution_authorized:true},{...packet,packet_sha256:p('0')},{...packet,max_packet_bytes:131072}]){
   assert.throws(()=>E.checkPacketPreview(x,1,524288));
  }
 }],
 ['comparison response rejects wrong pins and omitted occurrences',async()=>{
  const r=response('compare'),v=E.inspectRefreshResult(r,'compare',basis);assert.equal(v.comparison_sha256,comparison);
  for(const changes of [{original_proposal_sha256:p('0')},{execution_authorized:true},{packet_local_citations_not_interchangeable:false},
   {event_rows:[]},{event_rows:[{...comparisonDoc.event_rows[0],state:'verified_identity'}]},
   {fresh_coverage:{selected_event_occurrence_count:2}}]){
   assert.throws(()=>E.inspectRefreshResult(response('compare',changes),'compare',basis));
  }
  assert.throws(()=>E.inspectRefreshResult(response('compare',{}, {operation:'review'}),'compare',basis));
 }],
 ['fresh authoring response retains exact opt-in original scope',async()=>{
  assert.equal(E.inspectRefreshResult(response('author'),'author',basis).original_evidence_json,null);
  for(const changes of [{comparison_sha256:p('0')},{fresh_evidence_utf8_bytes:0},{original_evidence_json:'{}'},
   {original_evidence_included_by_explicit_selection:true},{fresh_evidence_is_only_observed_event_citation_source:false}]){
   assert.throws(()=>E.inspectRefreshResult(response('author',changes),'author',basis));
  }
  const old=JSON.stringify({...packetDoc,packet_sha256:original});
  const v=E.inspectRefreshResult(response('author',{original_evidence_json:old,original_evidence_utf8_bytes:size(old),original_evidence_included_by_explicit_selection:true}),'author',{...basis,include_original_evidence:true});
  assert.equal(v.original_evidence_json,old);
 }],
 ['fresh revision response cannot substitute ordinary proposal preview or packet',async()=>{
  assert.equal(E.inspectRefreshResult(response('review'),'review',basis).fresh_proposal_sha256,candidate);
  for(const changes of [{authoring_sha256:p('0')},{fresh_citation_rows:[]},{fresh_ordinary_review_required:false},
   {automatic_old_citation_reuse_performed:true},{fresh_proposal_sha256:p('0')}])assert.throws(()=>E.inspectRefreshResult(response('review',changes),'review',basis));
  for(const change of [{fresh_structural_preview:{...previewDoc,execution_authorized:true}},
   {fresh_structural_preview:{...previewDoc,lineage:{...previewDoc.lineage,packet_sha256:original}}},
   {fresh_packet_preview:{...packet,packet_sha256:original}}])assert.throws(()=>E.inspectRefreshResult(response('review',{},change),'review',basis));
 }]
 ];
}
const makeFile=raw=>({size:raw.byteLength,arrayBuffer:async()=>raw.slice().buffer});
for(const [name,run] of refreshCases({E,assert,makeFile}))test(name,run);
