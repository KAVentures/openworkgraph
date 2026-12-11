import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto,createHash} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as L from '../../dashboard/implementation_delivery_skill_runtime_link.js';
import * as C from '../../dashboard/implementation_delivery_skill_run_source.js';
import * as W from '../../dashboard/implementation_delivery_skill_runtime_comparison.js';
import * as J from '../../dashboard/implementation_delivery_skill_joint_improvement.js';
import * as R from '../../dashboard/implementation_delivery_joint_revision.js';
import * as D from '../../dashboard/implementation_delivery_revision_diff.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function runSourceCases({S,L,C,W,J,R,D,assert,rawHash}){
 const p=x=>x.repeat(64),utc=m=>new Date(m*60000).toISOString(),dep='dep_'+'1'.repeat(16);
 const flags=Object.fromEntries(['execution_authorized','deployment_verified','production_approval_granted','actual_runtime_identity_verified',
  'actual_executed_skill_verified','actual_reported_spec_verified','business_outcome_verified','source_authenticity_verified',
  'complete_runtime_population_verified','causal_effect_verified','external_sharing_authorized','actual_chronology_verified',
  'provider_contacted','runtime_contacted','new_runtime_store_created'].map(k=>[k,false]));
 const process={process_id:'process_1',process_revision:1};
 const row={project_id:'project_a',skill_name:'skill_a',target_id:'target_a',target_binding_sha256:p('1'),assignment_sha256:p('2'),
  decision_sha256:p('3'),desired_package_sha256:p('4'),desired_skill_sha256:p('5'),original_request_issued_minute:140,
  original_declared_release_valid_until_minute:160,request_sha256:p('6'),deployment_id:dep,expected_reported_spec_sha256:p('a'),
  mapping_review_sha256:p('7'),unmapped_reason:null};
 const runs=Array.from({length:3},(_,i)=>({reference:{deployment_id:dep,run_id:'run_'+i,run_sha256:String(i+1).repeat(64)},
  run_id:'run_'+i,attribution:i===2?'unknown':'attached_design',started_at:utc(151),finished_at:utc(152),
  status:i===1?'failed':'succeeded',reported_spec_sha256:i===2?null:p('a'),outcome_reported_verified:i===0,step_count:0}));
 const cases=[{case_id:'case_1',run_sha256:p('1'),resource_ref:'owg:r:'+'a'.repeat(32),terminal_activity_id:'terminal_1',expected_operation:'stripe_invoice_paid'},
  {case_id:'case_2',run_sha256:p('2'),resource_ref:'owg:r:'+'b'.repeat(32),terminal_activity_id:'terminal_1',expected_operation:'stripe_invoice_paid'}];
 async function setup(changes={},from=140){
  const m=await S.seal(L.MAP,{scope_sha256:p('8'),fleet_scope_sha256:p('9'),reviewer_id:'mapping_reviewer',review_record_sha256:p('f'),
   declared_review_minute:165,window_from_minute:from,window_before_minute:165,selected_target_assignment_count:1,mapped_target_assignment_count:1,
   unmapped_target_assignment_count:0,rows:[row],window_basis:'reported_run_start_half_open_utc',expected_spec_is_reviewed_mapping_declaration:true,
   original_file_contents_included:false,raw_run_contents_included:false,declared_time_only:true,...flags},'mapping_sha256');
  const s=await L.collectRuntimeSnapshot(m,m.mapping_sha256,row.request_sha256,async()=>({
   format:'openworkgraph.retained-run-evidence.v1',deployment_id:dep,attached_design_sha256:p('a'),population_sha256:p('d'),
   filters:L.runtimeFilters(m),matching_runs:3,matching_steps:0,status_counts:Object.fromEntries(L.RUN_STATES.map(k=>[k,runs.filter(r=>r.status===k).length])),
   rows:runs,offset:0,next_offset:null,reported_by_the_automation_not_verified_by_owg:true,execution_authorized:false,causal_claims:false,
   business_outcomes_verified:false,source_state_verified:false,runtime_contacted:false}),true);
  const spec={reviewer_id:'reviewer',review_record_sha256:p('f'),source_project_id:'source_project',idea_id:'idea_1',idea_revision:2,
   process_reference_sha256:await S.digest(process),maximum_baseline_age_minutes:10,maximum_post_delay_minutes:10,cases,...changes};
  const c=await C.freezeRunSourceCohort(m,m.mapping_sha256,s,s.snapshot_sha256,spec,true);
  return {m,s,c,spec,args:[m,m.mapping_sha256,s,s.snapshot_sha256,c,c.cohort_sha256]};
 }
 function original(i=0){
  const r=runs[i],x=cases[i];
  return {format:'openworkgraph.project-source-check-export.v1',project_id:'source_project',idea_id:'idea_1',idea_revision_at_check:2,
   process_reference:process,spec_sha256:p('a'),terminal_activity_id:x.terminal_activity_id,checked_at:utc(154),
   association_basis:'user_selected_project_run_expectation_and_exact_observed_record',run_reference:{deployment_id:dep,run_id:r.run_id,
    run_status:r.status,run_started_at:r.started_at,run_finished_at:r.finished_at,run_reported_spec_sha256:p('a'),attribution:'run_report_declared_exact_project_specification'},
   receipt:{format:'openworkgraph.source-operation-receipt.v1',resource_ref:x.resource_ref,expected_operation:x.expected_operation,availability:'source_reported',
    operation_verified:true,business_objective_verified:false,customer_outcome_verified:false,agent_caused_operation_verified:false,agent_execution_authorized:false,
    read_only:true,provider:'stripe',provider_record_kind:'invoice',provider_reported_state:'paid',verified_at:utc(153),
    verification_scope:'authenticated_source_provider_operational_state',no_customer_identity_or_native_record_id_included:true},
   receipt_body_persisted:false,agent_caused_operation_verified:false,business_objective_verified:false,reported_run_case_identity_verified:false,
   artifact_execution_verified:false,execution_authorized:false};
 }
 function baseline(i=0){
  return {format:'openworkgraph.source-state-receipt.v1',resource_ref:cases[i].resource_ref,source_type:'stripe_invoice',source_state_verified:true,
   verified_at:utc(150),reason:'source_state_reported',read_only:true,verification_scope:'authenticated_provider_current_record_state',
   source_status_refresh_requested:true,case_association_verified:false,historical_case_facts_verified:false,business_policy_compliance_verified:false,
   business_outcomes_verified:false,agent_execution_authorized:false,provider:'stripe',provider_record_kind:'invoice',provider_reported_state:'open'};
 }
 function local(d,h,changes={}){
  return {format:'openworkgraph.project-source-check-review.v1',project_id:d.project_id,export_id:'source_export_'+h,document_sha256:h,
   exported_at:d.checked_at,idea_revision_at_export:d.idea_revision_at_check,current_idea_revision:d.idea_revision_at_check,idea_revision_matches_export:true,
   exact_retained_export_bytes_match:true,process_expectation_status:'retained_expectation_matches',run_attribution_status:'retained_run_snapshot_matches',
   current_process_reference_status:'current',process_reference_is_current:true,latest_process_revision:1,
   historical_source_operation_reported_verified:d.receipt.operation_verified,historical_source_availability:d.receipt.availability,
   historical_source_checked_at:d.receipt.verified_at??null,source_read_performed:false,current_source_state_verified:false,receipt_body_persisted:false,
   receipt_body_returned:false,review_persisted:false,agent_caused_operation_verified:false,business_objective_verified:false,
   reported_run_case_identity_verified:false,artifact_execution_verified:false,execution_authorized:false,...changes};
 }
 function bytes(d,b,i=0){
  const source_json=JSON.stringify(d,null,2)+'\n',baseline_json=b===null?null:JSON.stringify(b)+'\n';
  return {case_id:cases[i].case_id,source_json,source_sha256:rawHash(source_json),baseline_json,baseline_sha256:baseline_json===null?null:rawHash(baseline_json)};
 }
 async function collect(g,d=original(),b=baseline(),i=0,changes={},read=async()=>{}){
  const spec=bytes(d,b,i);
  return C.collectRunSourceEvidence(...g.args,spec,async()=>local(d,spec.source_sha256,changes),read,true);
 }
 async function report(g,es){return C.makeRunSourceReport(...g.args,es.map(e=>({evidence:e,evidence_sha256:e.evidence_sha256})),true);}
 async function checkpoint(g,es){
  const v=await report(g,es),items=es.map(e=>({evidence:e,evidence_sha256:e.evidence_sha256}));
  return J.makeSourceCheckpoint(...g.args,items,v,v.report_sha256,true);
 }
 async function jointSetup({earlierSnapshot=true,sharedRun=false}={}){
  const g=await setup({},150),{format,mapping_sha256,...body}=g.m;
  const early=await S.seal(format,{...body,declared_review_minute:150,window_from_minute:140,window_before_minute:150},'mapping_sha256');
  const prior={...runs[0],reference:{...runs[0].reference,run_id:'earlier_run',run_sha256:sharedRun?p('1'):p('e')},
   run_id:'earlier_run',started_at:utc(145),finished_at:utc(146)};
  const snap=await L.collectRuntimeSnapshot(early,early.mapping_sha256,row.request_sha256,async()=>({
   format:'openworkgraph.retained-run-evidence.v1',deployment_id:dep,attached_design_sha256:p('a'),population_sha256:p('e'),
   filters:L.runtimeFilters(early),matching_runs:1,matching_steps:0,status_counts:Object.fromEntries(L.RUN_STATES.map(k=>[k,k==='succeeded'?1:0])),
   rows:[prior],offset:0,next_offset:null,reported_by_the_automation_not_verified_by_owg:true,execution_authorized:false,causal_claims:false,
   business_outcomes_verified:false,source_state_verified:false,runtime_contacted:false}),true);
  const oldCohort=await C.freezeRunSourceCohort(early,early.mapping_sha256,snap,snap.snapshot_sha256,
   {...g.spec,cases:[{...cases[0],run_sha256:prior.reference.run_sha256}]},true);
  const oldArgs=[early,early.mapping_sha256,snap,snap.snapshot_sha256,oldCohort,oldCohort.cohort_sha256];
  const oldReport=await C.makeRunSourceReport(...oldArgs,[],true);
  const oldCheckpoint=await J.makeSourceCheckpoint(...oldArgs,[],oldReport,oldReport.report_sha256,true);
  const evidence=await collect(g),lateCheckpoint=await checkpoint(g,[evidence]);
  const b={early,earlyPin:early.mapping_sha256,earlySnapshots:earlierSnapshot?[{snapshot:snap,snapshot_sha256:snap.snapshot_sha256}]:[],
   late:g.m,latePin:g.m.mapping_sha256,lateSnapshots:[{snapshot:g.s,snapshot_sha256:g.s.snapshot_sha256}]};
  const cmp=await W.makeRuntimeComparison(b.early,b.earlyPin,b.earlySnapshots,b.late,b.latePin,b.lateSnapshots,
   {reviewer_id:'comparison',review_record_sha256:p('f'),declared_review_minute:165},true);
  const runtime=await W.makeRuntimeImprovementContext(b,cmp,cmp.comparison_sha256,{
   reviewer_id:'runtime_reviewer',review_record_sha256:p('f'),declared_review_minute:166,
   selections:[{request_sha256:row.request_sha256,focus:'source_outcome_evidence',selection_review_sha256:p('f')}]},true);
  const jargs=[b,cmp,cmp.comparison_sha256,runtime,runtime.feedback_sha256];
  const item=v=>({checkpoint:v,checkpoint_sha256:v.checkpoint_sha256});
  const include=(side,v)=>({side,request_sha256:row.request_sha256,checkpoint_sha256:v.checkpoint_sha256,
   missing_reason:null,source_focus:'reported_transition_and_outcome'});
  const omit=side=>({side,request_sha256:row.request_sha256,checkpoint_sha256:null,missing_reason:'source_review_not_prepared',source_focus:null});
  const spec={reviewer_id:'joint_reviewer',review_record_sha256:p('f'),declared_review_minute:167,
   source_dispositions:[earlierSnapshot?include('earlier',oldCheckpoint):omit('earlier'),include('later',lateCheckpoint)]};
  return {g,b,cmp,runtime,jargs,spec,oldCheckpoint,lateCheckpoint,item,include,omit,evidence,
   items:earlierSnapshot?[item(oldCheckpoint),item(lateCheckpoint)]:[item(lateCheckpoint)]};
 }
 async function revisionSetup(){
  const g=await jointSetup(),context=await J.makeJointImprovement(...g.jargs,g.items,g.spec,true);
  const event='b1/execution:1111111111111111/event:2222222222222222';
  const original={format:'openworkgraph.ai-implementation-proposal.v1',packet_sha256:p('a'),author_model:'fixture',
   title:'Invoice workflow',outcome:{text:'Resolve the invoice',basis:'proposed',evidence_refs:[]},
   steps:[{text:'Review invoice',basis:'observed',evidence_refs:[event]}],exceptions:[],
   questions:['Who approves?','Who approves?','Missing evidence?'],approval_requirements:['Review by owner','Separate source review'],
   execution_options:[{environment:'human',description:'Review',required_tools:[],evaluation:'Held out',evidence_refs:[event]}]};
  const q={format:'openworkgraph.ai-implementation-evidence.v1',packet_sha256:p('a'),event_count:1,
   coverage_gaps:[{kind:'source_limit_reached'}],bundles:[{runs:[{events:[{ref:event,untrusted_observed_data:{window_title:'Synthetic observed work'}}]}]}],
   execution_authorized:false};
  const packet={packet_sha256:p('a'),execution_authorized:false,external_model_invoked:false,external_sharing_authorized:false,
   packet_json:JSON.stringify(q,null,2),instructions:'Original untrusted guide is not copied.'};
  packet.packet_bytes=new TextEncoder().encode(packet.packet_json).length;
  const basis={draft:{sources:['{}'],proposal:JSON.stringify(original,null,2)},pin:p('b'),packetPin:p('a'),proposalPin:await S.digest(original)};
  const spec={reviewer_id:'association_reviewer',review_record_sha256:p('e'),declared_review_minute:168,
   target_associations:[{request_sha256:row.request_sha256,association_review_sha256:p('f')}]};
  const args=[basis,packet,context,context.joint_sha256],handoff=await R.makeJointRevisionHandoff(...args,spec,true);
  const revised={...original,steps:[{text:'Review invoice and independently reconcile source',basis:'proposed',evidence_refs:[event]}],
   questions:['Who approves?','What is the updated source state?'],approval_requirements:['Separate source review','Escalate exceptions']};
  async function responseFor(candidate,changes={}){
   const proposal_sha256=await S.digest(candidate),review={format:'openworkgraph.ai-implementation-review.v1',status:'structural_review_only',
    packet_sha256:basis.packetPin,proposal_sha256,cited_event_count:1,selected_event_count:1,
    unresolved_question_count:candidate.questions.length,coverage_gaps:q.coverage_gaps,human_review_required:true,
    semantic_correctness_verified:false,source_authenticity_verified:false,deployment_verified:false,execution_authorized:false,spending_authorized:false};
   return S.seal('openworkgraph.ai-opportunity-handoff.v1',{
    lineage:{packet_sha256:basis.packetPin,proposal_sha256},review,state_on_create:'idea',assessment_on_create:null,
    execution_authorized:false,...changes
   },'preview_sha256');
  }
  return {g,context,basis,packet,original,revised,spec,args,handoff,responseFor};
 }
 async function detailedSetup(change=x=>x){
  const g=await revisionSetup(),revised=change(g.revised),raw=JSON.stringify(revised),response=await g.responseFor(revised);
  const delta=await R.makeJointRevisionDelta(...g.args,g.handoff,g.handoff.handoff_sha256,raw,response,true);
  const args=[...g.args,g.handoff,g.handoff.handoff_sha256,raw,response,delta,delta.revision_review_sha256];
  const diff=await D.makeDetailedRevisionDiff(...args,true);
  const inv=D.reviewInventory(diff),candidate=D.candidateRowInventory(diff);
  const spec={reviewer_id:'human_review',review_record_sha256:p('f'),declared_review_minute:170,
   area_dispositions:inv.areas.map(area=>({area,disposition:'reviewed_for_ordinary_review',review_record_sha256:p('e')})),
   removal_dispositions:inv.removals.map(x=>({finding_sha256:x.finding_sha256,disposition:'addressed_in_candidate',
    review_record_sha256:p('e'),candidate_section:'steps',candidate_row_index:0}))};
  return {g,revised,raw,response,delta,args,diff,inv,candidate,spec};
 }
 function sequences(max=4){
  const all=[[]];let previous=[[]];
  for(let n=1;n<=max;n++){previous=previous.flatMap(a=>['a','b'].map(x=>[...a,x]));all.push(...previous);}
  return all;
 }
 function independentLcs(a,b){
  const memo=new Map();
  function f(i,j){
   if(i===a.length||j===b.length)return 0;
   const k=i+'|'+j;if(memo.has(k))return memo.get(k);
   const v=a[i]===b[j]?1+f(i+1,j+1):Math.max(f(i+1,j),f(i,j+1));memo.set(k,v);return v;
  }
  return f(0,0);
 }
 return [
 ['exact occurrence alignment exhaustively preserves duplicate populations and optimal ordered anchors',async()=>{
  for(const a of sequences())for(const b of sequences()){
   const rows=D.exactOccurrenceAlignment(a,b),same=rows.filter(x=>x.kind==='unchanged'),moved=rows.filter(x=>x.kind==='moved');
   assert.equal(same.length,independentLcs(a,b));
   assert.deepEqual(rows.filter(x=>x.before_index!==null).map(x=>x.before_index).sort((a,b)=>a-b),a.map((_,i)=>i));
   assert.deepEqual(rows.filter(x=>x.after_index!==null).map(x=>x.after_index).sort((a,b)=>a-b),b.map((_,i)=>i));
   assert(same.every((x,i)=>i===0||x.after_index>same[i-1].after_index));
   for(const x of [...same,...moved])assert.equal(a[x.before_index],b[x.after_index]);
   for(const k of ['a','b'])assert.equal(rows.filter(x=>['unchanged','moved'].includes(x.kind)&&a[x.before_index]===k).length,
    Math.min(a.filter(x=>x===k).length,b.filter(x=>x===k).length));
   assert.deepEqual(rows,D.exactOccurrenceAlignment(a,b));
  }
 }],
 ['exact alignment distinguishes insertions from moves and retains exact duplicate occurrence indexes',async()=>{
  assert.deepEqual(D.exactOccurrenceAlignment(['a','b'],['x','a','b']).map(x=>x.kind),['unchanged','unchanged','added']);
  const reordered=D.exactOccurrenceAlignment(['a','b','a'],['b','a','a']);
  assert.equal(reordered.filter(x=>x.kind==='moved').length,1);
  assert.equal(reordered.filter(x=>x.kind==='removed').length,0);
  assert.equal(D.exactOccurrenceAlignment([{text:'a'}],[{text:'A'}]).length,2);
  assert.deepEqual(D.exactOccurrenceAlignment([{b:1,a:2}],[{a:2,b:1}]).map(x=>x.kind),['unchanged']);
 }],
 ['detailed revision retains exact steps, duplicate removed requirements, tool and citation counts',async()=>{
  const x=await detailedSetup(q=>({...q,execution_options:[{...q.execution_options[0],required_tools:['read_invoice','read_invoice','review']}]}));
  const d=x.diff,step=d.sections.find(s=>s.section==='steps');
  assert.equal(step.counts.removed,1);assert.equal(step.counts.added,1);
  assert.equal(step.rows.find(r=>r.kind==='removed').after,null);assert.equal(step.rows.find(r=>r.kind==='added').before,null);
  assert.equal(d.removed_requirement_count,3);assert.equal(x.inv.removals.length,3);
  assert.equal(new Set(x.inv.removals.map(r=>r.finding_sha256)).size,3);
  assert.equal(d.tool_rows.find(r=>r.tool==='read_invoice').after_count,2);
  assert.equal(d.tool_rows.find(r=>r.tool==='read_invoice').state,'newly_requested');
  assert.equal(d.citation_rows[0].before_occurrence_count,2);assert.equal(d.citation_rows[0].after_occurrence_count,2);
  assert.equal(d.original_observed_event_data_included,false);assert.equal(d.tool_availability_or_permission_verified,false);
  assert(!S.canonical(d).includes('Synthetic observed work'));assert.equal(d.execution_authorized,false);
  await D.verifyDetailedRevisionDiff(d,d.diff_sha256,x.args);
 }],
 ['citation removal and movement are explicit and exact source rows remain separate',async()=>{
  const x=await detailedSetup(q=>({...q,steps:[{...q.steps[0],evidence_refs:[]}]}));
  const d=x.diff,r=d.citation_rows[0];
  assert.equal(r.before_occurrence_count,2);assert.equal(r.after_occurrence_count,1);assert.equal(r.changed_occurrence_count,-1);
  assert.equal(d.area_rows.find(x=>x.area==='evidence_citations').requires_review,true);
  assert.equal(d.no_longer_cited_event_count,0);
  assert.equal(d.sections.find(x=>x.section==='steps').rows.find(x=>x.kind==='removed').citation_counts[0].after_count,0);
 }],
 ['human disposition requires exact changed areas and each removed duplicate occurrence',async()=>{
  const x=await detailedSetup(),d=x.diff,spec=x.spec;
  const v=await D.makeRevisionDisposition(d,d.diff_sha256,x.args,spec,true);
  assert.equal(v.reviewed_for_ordinary_review_only,true);assert.equal(v.ordinary_review_selection_blocked,false);
  assert.equal(v.required_removed_requirement_count,3);assert.equal(v.company_approval_granted,false);
  assert(v.removal_dispositions.every(r=>r.candidate_row_sha256===x.candidate.find(c=>c.section==='steps').row_sha256));
  assert(v.removal_dispositions.every(r=>r.semantic_resolution_verified===false));
  await D.verifyRevisionDisposition(v,v.disposition_sha256,d,d.diff_sha256,x.args);
  const blocked={...spec,area_dispositions:spec.area_dispositions.map((r,i)=>i? r:{...r,disposition:'needs_policy_review'})};
  const b=await D.makeRevisionDisposition(d,d.diff_sha256,x.args,blocked,true);
  assert.equal(b.ordinary_review_selection_blocked,true);assert.equal(b.reviewed_for_ordinary_review_only,false);
  const rejected={...spec,removal_dispositions:spec.removal_dispositions.map((r,i)=>i?r:{...r,disposition:'reject_candidate',candidate_section:null,candidate_row_index:null})};
  assert.equal((await D.makeRevisionDisposition(d,d.diff_sha256,x.args,rejected,true)).ordinary_review_selection_blocked,true);
 }],
 ['disposition refuses incomplete or duplicate occurrence coverage and nonexistent candidate rows',async()=>{
  const x=await detailedSetup(),d=x.diff,spec=x.spec;
  const make=s=>D.makeRevisionDisposition(d,d.diff_sha256,x.args,s,true);
  for(const changes of [{area_dispositions:[]},{removal_dispositions:[]},{declared_review_minute:167},
   {area_dispositions:spec.area_dispositions.map((r,i)=>i?spec.area_dispositions[0]:r)},
   {removal_dispositions:spec.removal_dispositions.map((r,i)=>i?spec.removal_dispositions[0]:r)},
   {removal_dispositions:spec.removal_dispositions.map((r,i)=>i?r:{...r,candidate_row_index:99})},
   {removal_dispositions:spec.removal_dispositions.map((r,i)=>i?r:{...r,disposition:'requires_independent_review'})}]){
   await assert.rejects(()=>make({...spec,...changes}));
  }
  await assert.rejects(()=>D.makeRevisionDisposition(d,d.diff_sha256,x.args,spec,false));
 }],
 ['exact detailed diff and dispositions reject resealed tampering and stale structural basis',async()=>{
  const x=await detailedSetup(),d=x.diff,v=await D.makeRevisionDisposition(d,d.diff_sha256,x.args,x.spec,true);
  const {format,diff_sha256,...body}=d,bad=await S.seal(format,{...body,removed_requirement_count:0},'diff_sha256');
  await assert.rejects(()=>D.verifyDetailedRevisionDiff(bad,bad.diff_sha256,x.args));
  const {format:df,disposition_sha256,...db}=v,forged=await S.seal(df,{...db,execution_authorized:true},'disposition_sha256');
  await assert.rejects(()=>D.verifyRevisionDisposition(forged,forged.disposition_sha256,d,d.diff_sha256,x.args));
  await assert.rejects(()=>D.verifyRevisionDisposition(v,v.disposition_sha256,d,p('0'),x.args));
  await assert.rejects(()=>D.makeDetailedRevisionDiff(...x.args.slice(0,-1),p('0'),true));
  await assert.rejects(()=>D.makeDetailedRevisionDiff(...x.args,false));
 }],
 ['operational revision preserves exact original packet and proposal bytes and selects only reviewed context',async()=>{
  const g=await revisionSetup(),v=g.handoff,info=await R.inspectJointRevisionContext(g.context,g.context.joint_sha256);
  assert.equal(info.selected_target_count,1);assert.equal(v.original_evidence_json,g.packet.packet_json);
  assert.equal(v.original_proposal_json,g.basis.draft.proposal);
  assert.equal(v.original_proposal_sha256,g.basis.proposalPin);assert.equal(v.operational_context.associated_target_count,1);
  assert.equal(v.proposal_to_runtime_association_independently_verified,false);
  assert.equal(v.original_private_checkpoints_replayed_here,false);assert.equal(v.external_ai_invoked,false);
  assert.equal(v.operational_context.rows[0].source_windows[1].source.selected_source_summary.reported_transition_count,1);
  assert(!S.canonical(v).includes('Original untrusted guide is not copied.'));
  for(const secret of ['owg:r:','source_json','source_project','earlier_run','run_0','case_1',dep])assert(!S.canonical(v.operational_context).includes(secret));
  await R.verifyJointRevisionHandoff(v,v.handoff_sha256,...g.args);
 }],
 ['operational revision rejects wrong original proposal pin, packet, missing association and explicit consent',async()=>{
  const g=await revisionSetup(),make=(b=g.basis,packet=g.packet,spec=g.spec,confirmed=true)=>R.makeJointRevisionHandoff(b,packet,g.context,g.context.joint_sha256,spec,confirmed);
  await assert.rejects(()=>make({...g.basis,proposalPin:p('0')}));
  await assert.rejects(()=>make({...g.basis,packetPin:p('0')}));
  await assert.rejects(()=>make(g.basis,{...g.packet,packet_bytes:1}));
  await assert.rejects(()=>make(g.basis,g.packet,{...g.spec,target_associations:[]}));
  await assert.rejects(()=>make(g.basis,g.packet,{...g.spec,target_associations:[{request_sha256:p('0'),association_review_sha256:p('f')}]}));
  await assert.rejects(()=>make(g.basis,g.packet,{...g.spec,target_associations:[...g.spec.target_associations,...g.spec.target_associations]}));
  await assert.rejects(()=>make(g.basis,g.packet,{...g.spec,declared_review_minute:166}));
  await assert.rejects(()=>make(g.basis,g.packet,g.spec,false));
 }],
 ['operational context projection refuses altered source and runtime denominators even if resealed',async()=>{
  const g=await revisionSetup();
  for(const mutate of [
   x=>{x.rows[0].windows[1].source.selected_source_summary.evidence_count=99;},
   x=>{x.runtime.rows[0].later.reported_spec_counts.declared_expected_spec=99;},
   x=>{x.rows[0].windows[1].source.operations[0].state_counts.missing_evidence=99;},
   x=>{x.rows[0].windows[1].source.snapshot_sha256=p('0');},
   x=>{x.runtime.rows[0].state='compared_retained_reports';x.runtime.rows[0].duplicate_run_id_count=1;},
   x=>{x.execution_authorized=true;}
  ]){
   const x=JSON.parse(S.canonical(g.context));mutate(x);delete x.joint_sha256;
   const bad={...x,joint_sha256:await S.digest(x)};
   await assert.rejects(()=>R.inspectJointRevisionContext(bad,bad.joint_sha256));
  }
 }],
 ['returned revision comparison retains exact multiplicity of removed questions and approvals',async()=>{
  const g=await revisionSetup(),raw=JSON.stringify(g.revised),response=await g.responseFor(g.revised);
  const candidate=await R.inspectRevisionCandidate(raw,g.basis,g.packet);
  assert.equal(candidate.proposal_sha256,response.lineage.proposal_sha256);
  const delta=await R.makeJointRevisionDelta(...g.args,g.handoff,g.handoff.handoff_sha256,raw,response,true);
  assert.deepEqual(delta.changed_fields,['steps','questions','approval_requirements']);
  assert.deepEqual(delta.removed_questions,['Who approves?','Missing evidence?']);
  assert.deepEqual(delta.removed_approval_requirements,['Review by owner']);
  assert.deepEqual(delta.added_questions,['What is the updated source state?']);
  assert.deepEqual(delta.added_approval_requirements,['Escalate exceptions']);
  assert.equal(delta.explicit_removed_requirements_require_human_review,true);assert.equal(delta.policy_preservation_verified,false);
  assert.equal(delta.actual_context_use_by_ai_verified,false);assert.equal(delta.execution_authorized,false);
 }],
 ['returned revision refuses unchanged, foreign packet, fabricated citations and altered preview',async()=>{
  const g=await revisionSetup(),raw=JSON.stringify(g.revised),response=await g.responseFor(g.revised);
  const delta=(text,preview,confirmed=true)=>R.makeJointRevisionDelta(...g.args,g.handoff,g.handoff.handoff_sha256,text,preview,confirmed);
  await assert.rejects(()=>R.inspectRevisionCandidate(g.basis.draft.proposal,g.basis,g.packet));
  await assert.rejects(()=>R.inspectRevisionCandidate(JSON.stringify({...g.revised,packet_sha256:p('0')}),g.basis,g.packet));
  await assert.rejects(()=>R.inspectRevisionCandidate(JSON.stringify({...g.revised,steps:[{...g.revised.steps[0],evidence_refs:['fabricated']}]}),g.basis,g.packet));
  await assert.rejects(()=>delta(raw,{...response,preview_sha256:p('0')}));
  await assert.rejects(()=>delta(raw,{...response,review:{...response.review,cited_event_count:2}}));
  const unauthorized=await g.responseFor(g.revised,{execution_authorized:true});await assert.rejects(()=>delta(raw,unauthorized));
  await assert.rejects(()=>delta(raw,response,false));
 }],
 ['private checkpoint retains exact original evidence and full missing case denominator',async()=>{
  const g=await setup(),e=await collect(g),v=await checkpoint(g,[e]);
  assert.equal(v.contains_original_source_documents,true);assert.equal(v.selected_case_count,2);assert.equal(v.retained_case_evidence_count,1);
  assert.equal(v.report.state_counts.missing_evidence,1);assert.equal(v.external_sharing_authorized,false);
  assert(S.canonical(v).includes('owg:r:'));assert(S.canonical(v).includes('source_json'));
  await J.verifySourceCheckpoint(g.m,g.m.mapping_sha256,g.s,g.s.snapshot_sha256,v,v.checkpoint_sha256);
  const empty=await checkpoint(g,[]);assert.equal(empty.contains_original_source_documents,false);
  assert.equal(empty.selected_case_count,2);assert.equal(empty.report.state_counts.missing_evidence,2);
  const e2=await collect(g,original(1),baseline(1),1),a=await checkpoint(g,[e,e2]),b=await checkpoint(g,[e2,e]);
  assert.equal(a.checkpoint_sha256,b.checkpoint_sha256);
 }],
 ['private checkpoint refuses altered report, wrong evidence and independent pin',async()=>{
  const g=await setup(),e=await collect(g),v=await checkpoint(g,[e]),r=await report(g,[e]);
  await assert.rejects(()=>J.makeSourceCheckpoint(...g.args,[{evidence:e,evidence_sha256:e.evidence_sha256}],r,r.report_sha256,false));
  await assert.rejects(()=>J.makeSourceCheckpoint(...g.args,[],r,r.report_sha256,true));
  await assert.rejects(()=>J.verifySourceCheckpoint(g.m,g.m.mapping_sha256,g.s,g.s.snapshot_sha256,v,p('0')));
  const {format,checkpoint_sha256,...body}=v,forged=await S.seal(format,{...body,external_sharing_authorized:true},'checkpoint_sha256');
  await assert.rejects(()=>J.verifySourceCheckpoint(g.m,g.m.mapping_sha256,g.s,g.s.snapshot_sha256,forged,forged.checkpoint_sha256));
 }],
 ['joint context reconstructs exact two source cohorts and flags reused source records without pooling',async()=>{
  const g=await jointSetup(),v=await J.makeJointImprovement(...g.jargs,g.items,g.spec,true);
  assert.equal(v.selected_target_count,1);assert.equal(v.source_window_count,2);
  assert.equal(v.source_window_state_counts.selected_source_review_included,2);assert.equal(v.source_checkpoints_included,2);
  const [a,b]=v.rows[0].windows;
  assert.equal(a.source.selected_source_summary.selected_case_count,1);
  assert.equal(a.source.selected_source_summary.state_counts.missing_evidence,1);
  assert.equal(b.source.selected_source_summary.selected_case_count,2);
  assert.equal(b.source.selected_source_summary.reported_transition_count,1);
  assert.equal(a.shared_source_record_count,1);assert.equal(b.shared_source_record_count,1);
  assert.equal(a.shared_run_digest_count,0);assert.equal(b.shared_run_digest_count,0);
  assert.equal(v.rows[0].source_transition_rate_difference,null);assert.equal(v.no_pooled_source_rate_or_cross_window_source_rate_change,true);
  assert.equal(v.business_outcome_verified,false);assert.equal(v.agent_causation_verified,false);assert.equal(v.external_ai_invoked,false);
  for(const secret of ['owg:r:','source_json','source_project','earlier_run','run_0','case_1',dep])assert(!S.canonical(v).includes(secret));
  await J.verifyJointImprovement(v,v.joint_sha256,...g.jargs,g.items);
 }],
 ['missing runtime snapshot and retained snapshot without review are different',async()=>{
  const g=await jointSetup({earlierSnapshot:false}),v=await J.makeJointImprovement(...g.jargs,g.items,g.spec,true);
  assert.equal(v.rows[0].windows[0].state,'runtime_snapshot_unavailable');
  assert.equal(v.rows[0].windows[0].source,null);assert.equal(v.rows[0].windows[0].shared_source_record_count,null);
  const h=await jointSetup(),spec={...h.spec,source_dispositions:[h.omit('earlier'),h.omit('later')]};
  const w=await J.makeJointImprovement(...h.jargs,[],spec,true);
  assert.equal(w.source_window_state_counts.source_review_not_included,2);
  assert.equal(w.source_checkpoints_included,0);assert.equal(w.missing_source_review_is_not_negative_outcome,true);
 }],
 ['joint context refuses unselected checkpoints, cross-window substitution and absent originals',async()=>{
  const g=await jointSetup();
  const fail=(items,dispositions)=>J.makeJointImprovement(...g.jargs,items,{...g.spec,source_dispositions:dispositions},true);
  await assert.rejects(()=>fail(g.items,[g.omit('earlier'),g.include('later',g.lateCheckpoint)]));
  await assert.rejects(()=>fail(g.items,[g.include('earlier',g.lateCheckpoint),g.include('later',g.oldCheckpoint)]));
  await assert.rejects(()=>fail([g.item(g.oldCheckpoint)],g.spec.source_dispositions));
  await assert.rejects(()=>fail([g.item(g.oldCheckpoint),g.item(g.oldCheckpoint)],g.spec.source_dispositions));
  await assert.rejects(()=>fail(g.items,[g.spec.source_dispositions[0]]));
  await assert.rejects(()=>fail(g.items,[g.spec.source_dispositions[0],g.spec.source_dispositions[0]]));
  const h=await jointSetup({earlierSnapshot:false});
  await assert.rejects(()=>J.inspectCheckpointForComparison(h.b,h.runtime,h.oldCheckpoint,h.oldCheckpoint.checkpoint_sha256));
 }],
 ['joint context preserves duplicate retained run warnings and refuses forged authority',async()=>{
  const g=await jointSetup({sharedRun:true}),v=await J.makeJointImprovement(...g.jargs,g.items,g.spec,true);
  assert.equal(v.rows[0].windows[0].shared_run_digest_count,1);
  assert.equal(v.rows[0].windows[1].shared_run_digest_count,1);
  assert.equal(v.runtime.rows[0].state,'duplicate_run_identity');
  const {format,joint_sha256,...body}=v,forged=await S.seal(format,{...body,company_approval_granted:true},'joint_sha256');
  await assert.rejects(()=>J.verifyJointImprovement(forged,forged.joint_sha256,...g.jargs,g.items));
  await assert.rejects(()=>J.verifyJointImprovement(v,v.joint_sha256,...g.jargs,[]));
  await assert.rejects(()=>J.makeJointImprovement(...g.jargs,g.items,g.spec,false));
  await assert.rejects(()=>J.makeJointImprovement(...g.jargs,g.items,{...g.spec,declared_review_minute:165},true));
 }],
 ['complete selected denominator excludes other and unknown specifications',async()=>{
  const g=await setup({cases:[cases[0]]});assert.equal(g.c.retained_run_count,3);assert.equal(g.c.eligible_run_count,2);
  assert.equal(g.c.selected_case_count,1);assert.equal(g.c.unselected_eligible_run_count,1);assert.equal(g.c.other_or_unknown_spec_run_count,1);
  await C.inspectRunSourceCohort(...g.args);assert.equal(g.c.representativeness_verified,false);
 }],
 ['duplicate run, case, source record and out of cohort selections refused',async()=>{
  for(const rows of [[cases[0],cases[0]],[cases[0],{...cases[1],run_sha256:cases[0].run_sha256}],
   [cases[0],{...cases[1],resource_ref:cases[0].resource_ref}],[{...cases[0],run_sha256:p('3')}],[]])
   await assert.rejects(()=>setup({cases:rows}));
 }],
 ['reported source transition brackets reported run without claiming causation',async()=>{
  const g=await setup(),order=[],d=original(),spec=bytes(d,baseline());
  const e=await C.collectRunSourceEvidence(...g.args,spec,async(a,b,raw)=>{order.push('source');assert.equal(a,'idea_1');assert.equal(b,'source_project');assert.equal(raw,spec.source_json);return local(d,spec.source_sha256);},
   async run=>{order.push('run');assert.equal(run.reference.run_sha256,p('1'));},true);
  assert.deepEqual(order,['run','source','run']);assert.equal(e.state,'reported_transition_brackets_run');assert.equal(e.agent_causation_verified,false);
  await C.inspectRunSourceEvidence(...g.args,e,e.evidence_sha256);
 }],
 ['missing, unavailable, old and already expected baselines stay distinct',async()=>{
  const g=await setup(),b=baseline(),unavailable={...b,source_state_verified:false,verified_at:null,reason:'unknown'};
  delete unavailable.provider;delete unavailable.provider_record_kind;delete unavailable.provider_reported_state;
  for(const [x,state] of [[null,'baseline_missing'],[unavailable,'baseline_unavailable'],[{...b,verified_at:utc(140)},'baseline_too_old'],
   [{...b,verified_at:utc(151)},'baseline_not_before_run'],[{...b,provider_reported_state:'paid'},'baseline_already_expected']])
   assert.equal((await collect(g,original(),x)).state,state);
 }],
 ['nanosecond timing and post-finish delay boundary are exact',async()=>{
  const g=await setup(),d=original(),b=baseline();
  d.receipt.verified_at='1970-01-01T02:32:00.000000000Z';b.verified_at='1970-01-01T02:30:59.999999999Z';
  assert.equal((await collect(g,d,b)).state,'reported_transition_brackets_run');
  d.receipt.verified_at='1970-01-01T02:31:59.999999999Z';assert.equal((await collect(g,d,b)).state,'post_state_outside_review_window');
  d.checked_at=utc(164);d.receipt.verified_at='1970-01-01T02:42:00.000000001Z';assert.equal((await collect(g,d,b)).state,'post_state_outside_review_window');
 }],
 ['wrong original project, process, run metadata, operation or source identity refuses before local reads',async()=>{
  const g=await setup();let calls=0;
  for(const change of [d=>d.project_id='other',d=>d.process_reference={process_id:'other'},d=>d.run_reference.run_id='other',
   d=>d.run_reference.run_status='failed',d=>d.receipt.resource_ref='owg:r:'+'c'.repeat(32)]){
   const d=original();change(d);const spec=bytes(d,baseline());await assert.rejects(()=>C.collectRunSourceEvidence(...g.args,spec,async()=>{calls++;},async()=>{calls++;},true));
  }
  assert.equal(calls,0);
 }],
 ['bad original pin, duplicate JSON and wrong baseline refused before read',async()=>{
  const g=await setup(),d=original(),v=bytes(d,baseline()),read=async()=>{throw Error('must not read');};
  await assert.rejects(()=>C.collectRunSourceEvidence(...g.args,{...v,source_sha256:p('0')},read,read,true),/bytes differ/);
  const duplicate=v.source_json.replace('"project_id": "source_project",','"project_id": "source_project","project_id":"source_project",');
  await assert.rejects(()=>C.collectRunSourceEvidence(...g.args,{...v,source_json:duplicate,source_sha256:rawHash(duplicate)},read,read,true),/Duplicate/);
  await assert.rejects(()=>collect(g,d,baseline(1),0,{},read),/identity differs/);
 }],
 ['stale local reference or changed idea remains unresolved',async()=>{
  const g=await setup();
  for(const change of [{run_attribution_status:'retained_run_snapshot_changed'},{current_idea_revision:3,idea_revision_matches_export:false},
   {process_reference_is_current:false},{process_expectation_status:'retained_expectation_unavailable_or_changed'}])
   assert.equal((await collect(g,original(),baseline(),0,change)).state,'local_reference_needs_review');
 }],
 ['unestablished operation is not a negative business outcome',async()=>{
  const g=await setup(),d=original(),r=d.receipt;
  for(const k of ['provider','provider_record_kind','provider_reported_state','verified_at','verification_scope','no_customer_identity_or_native_record_id_included'])delete r[k];
  r.operation_verified=false;r.availability='unknown';r.reason='not_established';
  const e=await collect(g,d);assert.equal(e.state,'operation_not_established');assert.equal(e.business_outcome_verified,false);
 }],
 ['source local review cannot assert new source read or alter original receipt',async()=>{
  const g=await setup();
  for(const change of [{source_read_performed:true},{document_sha256:p('0')},{historical_source_operation_reported_verified:false},{reported_run_case_identity_verified:true}])
   await assert.rejects(()=>collect(g,original(),baseline(),0,change));
 }],
 ['missing cases and reported false flag preserved, minimized report omits private source bytes',async()=>{
  const g=await setup(),e=await collect(g),r=await report(g,[e]);assert.equal(r.selected_case_count,2);assert.equal(r.state_counts.missing_evidence,1);
  assert.equal(r.rows[1].reported_run_outcome_flag,false);assert.equal(r.rows[1].historical_expected_operation_reported,null);
  assert.equal(r.source_evidence_population_complete,false);assert.equal(r.reported_transition_count,1);
  assert(!S.canonical(r).includes('owg:r:'));assert(!S.canonical(r).includes('source_project'));assert(!S.canonical(r).includes('run_0'));
  await C.verifyRunSourceReport(...g.args,[{evidence:e,evidence_sha256:e.evidence_sha256}],r,r.report_sha256);
  const e2=await collect(g,original(1),baseline(1),1),r2=await report(g,[e,e2]);assert.equal(r2.source_evidence_population_complete,true);
  assert.equal(r2.rows[1].reported_run_status,'failed');assert.equal(r2.rows[1].state,'reported_transition_brackets_run');
 }],
 ['duplicate evidence and re-sealed fabricated verdict refused',async()=>{
  const g=await setup(),e=await collect(g);await assert.rejects(()=>report(g,[e,e]));
  const {format,evidence_sha256,...body}=e;
  const bad=await S.seal(format,{...body,state:'baseline_missing'},'evidence_sha256');
  await assert.rejects(()=>C.inspectRunSourceEvidence(...g.args,bad,bad.evidence_sha256));
 }],
 ['source improvement context retains every case and separates reporting from source transition',async()=>{
  const g=await setup(),e=await collect(g),r=await report(g,[e]),items=[{evidence:e,evidence_sha256:e.evidence_sha256}];
  const spec={reviewer_id:'improvement_reviewer',review_record_sha256:p('f'),declared_review_minute:166,focus:'held_out_case_design'};
  const v=await C.makeRunSourceImprovement(...g.args,items,r,r.report_sha256,spec,true);
  assert.equal(v.selected_source_summary.selected_case_count,2);assert.equal(v.selected_source_summary.reported_transition_count,1);
  assert.equal(v.selected_source_summary.state_counts.missing_evidence,1);
  assert.equal(v.selected_source_summary.reported_status_counts.failed,1);
  assert.equal(v.selected_source_summary.outcome_flag_by_source_state.reported_false.missing_evidence,1);
  assert.equal(v.selected_source_summary.status_by_source_state.succeeded.reported_transition_brackets_run,1);
  assert.equal(v.operations[0].expected_operation,'stripe_invoice_paid');assert.equal(v.operations[0].selected_case_count,2);
  assert.equal(v.unselected_eligible_run_count,0);assert.equal(v.other_or_unknown_spec_run_count,1);
  assert.equal(v.business_outcome_verified,false);assert.equal(v.external_ai_invoked,false);assert.equal(v.agent_causation_verified,false);
  assert(!S.canonical(v).includes('owg:r:'));assert(!S.canonical(v).includes('run_0'));assert(!S.canonical(v).includes('case_1'));
  assert(!S.canonical(v).includes(dep));assert(!S.canonical(v).includes('source_project'));
  await C.verifyRunSourceImprovement(...g.args,items,r,r.report_sha256,v,v.feedback_sha256);
 }],
 ['source improvement context refuses altered original population and approval assertions',async()=>{
  const g=await setup(),r=await report(g,[]),spec={reviewer_id:'improvement_reviewer',review_record_sha256:p('f'),
   declared_review_minute:166,focus:'missing_source_evidence'};
  const v=await C.makeRunSourceImprovement(...g.args,[],r,r.report_sha256,spec,true);
  assert.equal(v.selected_source_summary.state_counts.missing_evidence,2);assert.equal(v.selected_source_summary.reported_transition_count,0);
  assert.equal(v.source_evidence_population_complete,false);assert.equal(v.selected_cases_not_population_estimate,true);
  for(const changes of [{focus:'approve_automatically'},{declared_review_minute:164},{reviewer_id:'invalid name'}])
   await assert.rejects(()=>C.makeRunSourceImprovement(...g.args,[],r,r.report_sha256,{...spec,...changes},true));
  await assert.rejects(()=>C.makeRunSourceImprovement(...g.args,[],r,r.report_sha256,spec,false));
  const {feedback_sha256,...body}=v;const forged={...body,company_approval_granted:true};
  const bad={...forged,feedback_sha256:await S.digest(forged)};
  await assert.rejects(()=>C.verifyRunSourceImprovement(...g.args,[],r,r.report_sha256,bad,bad.feedback_sha256));
  const e=await collect(g),items=[{evidence:e,evidence_sha256:e.evidence_sha256}];
  await assert.rejects(()=>C.verifyRunSourceImprovement(...g.args,items,r,r.report_sha256,v,v.feedback_sha256));
 }],
 ['changed retained run refuses entire case and no implicit read without consent',async()=>{
  const g=await setup(),d=original(),v=bytes(d,baseline());let n=0;
  const read=async()=>{n++;if(n===2)throw Error('run changed');};
  await assert.rejects(()=>C.collectRunSourceEvidence(...g.args,v,async()=>local(d,v.source_sha256),read,true),/run changed/);
  assert.equal(n,2);
  await assert.rejects(()=>C.collectRunSourceEvidence(...g.args,v,async()=>{},read,false),/Explicit/);assert.equal(n,2);
 }]
 ];
}
for(const [name,run] of runSourceCases({S,L,C,W,J,R,D,assert,rawHash:v=>createHash('sha256').update(v,'utf8').digest('hex')}))test(name,run);
