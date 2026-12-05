import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash,webcrypto} from 'node:crypto';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as o from '../../dashboard/implementation_delivery_operator.js';
import * as session from '../../dashboard/implementation_delivery_session.js';
import * as a from '../../dashboard/implementation_delivery_acceptance.js';
import * as audit from '../../dashboard/implementation_delivery_audit.js';
import * as intake from '../../dashboard/implementation_delivery_audit_intake.js';
import * as remediation from '../../dashboard/implementation_delivery_remediation.js';
import * as native from '../../dashboard/implementation_delivery_native_inspection.js';
import * as source from '../../dashboard/implementation_delivery_source_inspection.js';
import {createObserver} from '../../shared/native_client_observation.mjs';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const sha=text=>createHash('sha256').update(text,'utf8').digest('hex');

/* All fixtures use the existing study, work-order, discovery, grade,
 * delivery and custodian APIs. No mocked validation or synthetic ledger
 * bypass is used. Only external source/client evidence is synthetic. */
export function deliveryAuditCases({s,d,o,session,a,audit,intake,remediation,native,source,createObserver,sha,assert}){
  const p=n=>n.toString(16).repeat(64),clone=x=>JSON.parse(s.canonical(x));
  const observer=createObserver(sha),encoder=new TextEncoder(),ref='owg:r:'+'a'.repeat(32);
  const eventId=(arm,n)=>(arm==='native'?'10000000':'20000000')+'-0000-4000-8000-'+String(n).padStart(12,'0');
  const nativeSetup=(body,key)=>({...body,[key]:observer.digest(body)});
  function file(name,value,raw=false){
    const text=raw?value:JSON.stringify(value,null,2)+'\n',bytes=encoder.encode(text);
    return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.slice().buffer,sha:sha(text)};
  }
  async function repin(value,key,overrides){
    const {format,...rest}=Object.fromEntries(Object.entries(value).filter(([k])=>k!==key));
    return s.seal(format,{...rest,...overrides},key);
  }
  function baseline(){
    return file('frozen-state.json',{
      format:'openworkgraph.source-state-receipt.v1',resource_ref:ref,source_type:'stripe_invoice',
      source_state_verified:true,verified_at:'2026-11-28T11:00:00.123456+00:00',reason:'source_state_reported',read_only:true,
      verification_scope:'authenticated_provider_current_record_state',source_status_refresh_requested:true,
      case_association_verified:false,historical_case_facts_verified:false,business_policy_compliance_verified:false,
      business_outcomes_verified:false,agent_execution_authorized:false,
      provider:'stripe',provider_record_kind:'invoice',provider_reported_state:'open'
    });
  }
  async function sourceFixture(arm,{unknown=false,stale=false}={}){
    const n=arm==='native'?1:2;
    const receipt={format:'openworkgraph.source-operation-receipt.v1',resource_ref:ref,expected_operation:'stripe_invoice_paid',
      availability:unknown?'unknown':'source_reported',operation_verified:!unknown,read_only:true,
      business_objective_verified:false,customer_outcome_verified:false,agent_caused_operation_verified:false,agent_execution_authorized:false,
      ...(unknown?{reason:'provider_state_not_expected_operation'}:{
        provider:'stripe',provider_record_kind:'invoice',provider_reported_state:'paid',
        verified_at:'2026-11-28T12:00:0'+n+'.123456+00:00',
        verification_scope:'authenticated_source_provider_operational_state',no_customer_identity_or_native_record_id_included:true})};
    const doc={format:'openworkgraph.project-source-check-export.v1',project_id:'private_project',idea_id:'private_idea',
      idea_revision_at_check:stale?1:2,process_reference:{workflow_id:'wf_private',revision:1,content_sha256:p(2)},spec_sha256:p(1),
      terminal_activity_id:'terminal_1',checked_at:'2026-11-28T12:01:0'+n+'+00:00',
      association_basis:'user_selected_project_expectation_and_exact_observed_record',receipt,receipt_body_persisted:false,
      agent_caused_operation_verified:false,business_objective_verified:false,reported_run_case_identity_verified:false,
      artifact_execution_verified:false,execution_authorized:false};
    const sourceFile=file('original-source.json',doc),sourcePin=sourceFile.sha;
    const caseId='case_'+arm,decl={expected_idea_revision:2,cases:[
      {case_id:caseId,terminal_activity_id:'terminal_1',expected_operation:'stripe_invoice_paid',resource_ref:ref,document_sha256:sourcePin}]};
    const report=await s.seal('openworkgraph.project-source-cohort-review.v1',{
      idea_id:'private_idea',project_id:'private_project',idea_revision:2,spec_sha256:p(1),
      declaration_sha256:await s.digest(decl.cases),case_count:1,
      historical_operation_reported_verified_count:unknown?0:1,historical_operation_not_established_count:unknown?1:0,
      missing_document_count:0,local_reference_needs_review_count:stale?1:0,cases:[{
        case_id:caseId,document_sha256:sourcePin,status:unknown?'historical_operation_not_established':'historical_operation_reported_verified',
        historical_operation_reported_verified:!unknown,local_reference_needs_review:stale,run_attribution_status:'no_run_selected_at_export'}],
      source_read_performed:false,review_persisted:false,snapshot_is_atomic_across_stores:false,case_association_verified:false,
      current_source_state_verified:false,business_outcomes_verified:false,execution_authorized:false
    },'review_sha256');
    return {sourcePin,caseId,sourceFile,declarationFile:file('declaration.json',decl),reportFile:file('cohort.json',report),reportPin:report.review_sha256};
  }
  function nativeFixture(arm,{deviation=false,missing=false}={}){
    const skill='---\nname: demo\n---\nSynthetic skill '+arm;
    const task='/demo synthetic-input',policy='synthetic reviewed policy',answer='synthetic final result '+arm;
    const setup=nativeSetup({format:'openworkgraph.native-skill-project-receipt.v1',operation:'review',
      package_sha256:p(1),packet_sha256:p(2),proposal_sha256:p(3),skill_relative_path:'.claude/skills/demo/SKILL.md',
      skill_sha256:sha(skill),exact_installed_file_checked:true,skill_present_after_operation:true,
      project_isolation_verified:false,client_discovery_verified:false,skill_invocation_verified:false,
      client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
    const setupJson=JSON.stringify(setup,null,2);
    const plan=observer.prepare({capture_id:eventId(arm,1),declared_client_version:'2.1.400',
      setup,setup_pin:setup.receipt_sha256,setup_file_sha256:sha(setupJson),installed_skill_sha256:sha(skill),
      project_path:'/private/project',task_text:task,task_sha256:sha(task),policy_record_sha256:sha(policy),
      reviewed_tool_names:['Read'],prepared_at_ms:1000,confirm_isolated:true});
    function event(type,n,detail){
      return observer.record(plan,plan.plan_sha256,{hook_event_name:type,session_id:'private-'+arm,
        permission_mode:'default',cwd:'/private/project',...detail},
        {event_id:eventId(arm,n),observed_at_ms:1000+n,resolved_cwd:'/private/project',payload_sha256:p(9)});
    }
    const events=[event('SessionStart',2,{source:'startup'}),
      event('UserPromptExpansion',3,{command_name:'demo',command_source:'projectSettings',expansion_type:'slash_command',prompt:task}),
      event('UserPromptSubmit',4,{prompt:'private expanded prompt'}),
      event('PreToolUse',5,{tool_name:deviation?'Bash':'Read',tool_use_id:'private-call'}),
      event('PostToolUse',6,{tool_name:deviation?'Bash':'Read',tool_use_id:'private-call'}),
      event('Stop',7,{last_assistant_message:answer,stop_hook_active:false}),
      event('SessionEnd',8,{reason:'prompt_input_exit'})];
    const review=observer.review(plan,plan.plan_sha256,events,{closed_at_ms:1100,
      installed_skill_sha256_after:sha(skill),output_file_sha256:sha(answer),operator_confirmed_session_closed:true});
    const reviewJson=observer.canonical(review)+'\n',reviewPin=sha(reviewJson);
    const originals={setup:file('setup.json',setupJson,true),skill:file('SKILL.md',skill,true),
      task:missing?null:file('task.txt',task,true),policy:file('policy.txt',policy,true),output:file('output.txt',answer,true)};
    const spec={planFile:file('plan.json',observer.canonical(plan)+'\n',true),planPin:plan.plan_sha256,
      reviewFile:file('review.json',reviewJson,true),reviewPin:review.review_sha256,reviewFilePin:reviewPin,
      eventFiles:events.map(e=>file(e.event_id+'.json',observer.canonical(e)+'\n',true)),originalFiles:originals,confirmed:true};
    return {spec,skillPin:sha(skill),setupPin:sha(setupJson),invocationPin:reviewPin,outputPin:sha(answer)};
  }
  async function fixture(opts={}){
    const frozen=baseline(),nativeArtifacts={},sourceArtifacts={};
    for(const arm of s.ARMS){
      nativeArtifacts[arm]=nativeFixture(arm,{deviation:opts.deviation===arm,missing:opts.missingOriginal===arm});
      sourceArtifacts[arm]=await sourceFixture(arm,{unknown:opts.sourceUnknown===arm,stale:opts.sourceStale===arm});
    }
    if(opts.reuseSource)sourceArtifacts.owg=sourceArtifacts.native;
    const unit={unit_id:'private_unit',team_id:'private_team',workflow_family:'invoice',source_state_sha256:frozen.sha,
      documentation_sha256:p(2),connector_scope_sha256:p(3),task_sha256:p(4),model_id:'fixture_model',
      model_settings_sha256:p(5),review_rubric_sha256:p(6),consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),
      operators:{native:'private_native_operator',owg:'private_owg_operator'},
      truth:[{truth_id:'private_truth',importance:'critical',evidence_sha256:p(9),description:'Private reference truth'},
        {truth_id:'unattempted_truth',importance:'standard',evidence_sha256:p(10),description:'Second reference truth'}]};
    const plan=await s.freezeStudy({study_id:'private_study',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[unit]},true);
    const protocolSpec=d.protocolTemplate(plan,100,100);
    Object.assign(protocolSpec,{acceptance_rubric_sha256:p(11),labor_policy_sha256:p(12),cost_policy_sha256:p(13)});
    const protocol=await d.freezeProtocol(plan,plan.plan_sha256,protocolSpec,true);
    let state=await session.begin(plan,plan.plan_sha256);
    state=await session.setProtocol(state,protocol,protocol.protocol_sha256);
    for(const arm of s.ARMS){
      const order=await o.makeWorkOrder(plan,plan.plan_sha256,protocol,protocol.protocol_sha256,unit.unit_id,arm,true);
      const ret=o.workReturnTemplate(order);ret.request_sha256=p(12);ret.output_sha256=p(13);
      ret.assigned_context_only_declared=true;
      ret.scope_artifacts_matched_declared=Object.fromEntries(Object.keys(ret.scope_artifacts_matched_declared).map(k=>[k,true]));
      ret.candidates=[{candidate_id:'candidate',description:'Proposed candidate',output_sha256:p(14)}];
      const returned=await o.makeWorkReturn(order,order.order_sha256,ret,true);
      const bundle={work_order:order,order_sha256:order.order_sha256,work_return:returned,return_sha256:returned.return_sha256};
      state=await session.setReturn(state,bundle,bundle.return_sha256);
    }
    state=await session.generateBlind(state,true);
    const dp=state.blind_packet,discoveryGrades=[];
    for(const item of dp.items)discoveryGrades.push(await o.makeGrade(dp,dp.packet_sha256,item.blind_id,'discovery_reviewer','matched','private_truth',p(15)));
    const gradeReturn=await o.makeGradeReturn(dp,dp.packet_sha256,'discovery_reviewer',discoveryGrades,true);
    state=await session.setGrades(state,gradeReturn,gradeReturn.grades_sha256);
    const derived=await session.derive(state),reviewPin=derived.discovery_review.review_sha256,basis=derived.basis;
    const ledger=d.ledgerTemplate(plan,derived.discovery_review),selected=[];
    for(const arm of s.ARMS){
      const n=nativeArtifacts[arm],f=sourceArtifacts[arm];
      const row=ledger.delivery.find(r=>r.arm===arm&&r.truth_id==='private_truth');
      const attempt={attempt_id:'try_'+arm,started_minute:110,finished_minute:120,status:'review_pending',skill_sha256:n.skillPin};
      Object.assign(row,{status:'review_pending',candidate_id:'candidate',candidate_output_sha256:p(14),attempts:[attempt]});
      selected.push({attempt_id:attempt.attempt_id,reviewed_spec_sha256:p(3),client_setup_sha256:n.setupPin,
        invocation_sha256:n.invocationPin,output_sha256:n.outputPin,source_check_sha256:f.sourcePin});
      if(!opts.openInventory){
        const cov=ledger.coverage.find(r=>r.arm===arm);
        Object.assign(cov,{window_closed_declared:true,attempt_inventory_complete_declared:true,attempt_inventory_sha256:p(10),
          labor_complete_declared:true,nonlabor_complete_declared:true,labor_inventory_sha256:p(11),nonlabor_inventory_sha256:p(12)});
      }
    }
    let idCounter=0;
    async function packetFor(selection,tag='original'){
      return a.makePacket(basis,reviewPin,protocol,protocol.protocol_sha256,ledger,selection,true,
        ()=>tag+'_blind_'+(++idCounter),arr=>arr.slice().reverse());
    }
    const {packet,key}=await packetFor(selected);
    function gradeRows(pack,unresolved=false,overrides={}){
      return pack.items.map(item=>unresolved?{blind_id:item.blind_id,disposition:'unresolved'}:{
        blind_id:item.blind_id,disposition:'reviewed',reviewed_minute:130,review_evidence_sha256:p(8),
        artifact_matches_declared:Object.fromEntries(a.ARTIFACTS.map(k=>[k,true])),
        ...Object.fromEntries(a.FLAGS.map(k=>[k,k!=='consequential_wrong_action'])),...overrides});
    }
    async function archiveFor(pack,key,unresolved=false,overrides={},reviewer='delivery_reviewer'){
      const returned=await a.makeReturn(pack,pack.packet_sha256,reviewer,gradeRows(pack,unresolved,overrides),true);
      return {packet:pack,packet_pin:pack.packet_sha256,key,key_pin:key.key_sha256,returned,return_pin:returned.return_sha256};
    }
    const archive=await archiveFor(packet,key),pending=clone(ledger);
    let finalLedger=ledger;
    if(!opts.pending){
      const applied=await a.applyReturn(basis,reviewPin,protocol,protocol.protocol_sha256,ledger,
        packet,packet.packet_sha256,key,key.key_sha256,archive.returned,archive.return_pin,true);
      finalLedger=applied.ledger_spec;
    }
    state=await session.freezeLedgerSpec(state,finalLedger);
    const checkpoint=await session.checkpoint(state,true);
    const inputs={studyCheckpoint:checkpoint,studyCheckpointPin:checkpoint.checkpoint_sha256,archives:[archive],custody:[]};
    async function addCustody(arms=s.ARMS){
      const rows=[];
      for(const arm of arms){
        const item=key.mapping.find(m=>m.arm===arm),n=nativeArtifacts[arm],f=sourceArtifacts[arm];
        const receipt=await native.inspectLocalObservation(n.spec);
        const binding=await native.bindAcceptanceInspection({receipt,receiptPin:receipt.inspection_sha256,packet,packetPin:packet.packet_sha256,
          blindId:item.blind_id,confirmed:true});
        const src=await source.inspectLocalSourceEvidence({packet,packetPin:packet.packet_sha256,blindId:item.blind_id,caseId:f.caseId,
          sourceFile:f.sourceFile,declarationFile:f.declarationFile,reportFile:f.reportFile,reportPin:f.reportPin,
          baselineFile:opts.noBaseline?null:frozen,confirmed:true});
        rows.push({packet_pin:packet.packet_sha256,blind_id:item.blind_id,
          native:{receipt,receipt_pin:receipt.inspection_sha256,binding,binding_pin:binding.binding_sha256},
          source:{receipt:src,receipt_pin:src.inspection_sha256}});
      }
      return rows;
    }
    return {inputs,archive,packet,key,selected,packetFor,archiveFor,gradeRows,addCustody,state,plan,protocol,pending,basis,reviewPin};
  }
  const run=inputs=>audit.auditStudy({...inputs,confirmed:true});
  async function fully(opts={}){
    const f=await fixture(opts);
    f.inputs.custody=await f.addCustody();
    return f;
  }
  function find(result,arm){return result.attempts.find(r=>r.arm===arm);}
  async function extra(f,{unresolved=false,overrides={},reviewer='delivery_reviewer'}={}){
    const q=await f.packetFor(f.selected,'extra');
    return f.archiveFor(q.packet,q.key,unresolved,overrides,reviewer);
  }
  async function filesFor(f){
    const files=[file('packet.json',f.archive.packet),file('key.json',f.archive.key),file('return.json',f.archive.returned)];
    for(const c of f.inputs.custody){
      if(c.native)files.push(file('native.json',c.native.receipt),file('binding.json',c.native.binding));
      if(c.source)files.push(file('source.json',c.source.receipt));
    }
    return files;
  }
  return [
    ['complete frozen-study original grade and custody audit, no authority or grade mutation',async()=>{
      const f=await fully(),r=await run(f.inputs);
      assert.equal(r.audit_status,'retained_review_and_custody_consistent');
      assert.equal(r.totals.attempts.reviewed_attempt_count,2);
      assert.equal(r.totals.attempts.reviewed_unique_grade_reconciled_count,2);
      assert.equal(r.totals.attempts.reviewed_dual_custody_consistency_count,2);
      assert.equal(r.totals.opportunities.planned_opportunity_count,4);
      assert.equal(r.totals.opportunities.no_retained_attempt_count,2);
      assert.equal(r.totals.opportunities.declared_usable_opportunity_count,2);
      assert.equal(r.totals.opportunities.declared_usable_opportunity_without_dual_custody_consistency_count,0);
      assert.equal(r.original_delivery_report_modified,false);assert.equal(r.automatic_grade_performed,false);
      assert.equal(r.client_invocation_verified,false);assert.equal(r.source_outcomes_independently_verified,false);
      assert.equal(r.deployment_authorized,false);assert.equal(r.execution_authorized,false);
      assert.equal(r.custody_original_artifacts_recomputed_by_this_audit,false);
      assert.equal(r.teams[0].team_id,'private_team');
      await audit.verifyAudit(r,r.audit_sha256,f.inputs);
    }],
    ['empty archive collection cannot hide reviewed or unattempted denominator',async()=>{
      const f=await fixture(),r=await run({...f.inputs,archives:[]});
      assert.equal(r.audit_status,'review_archive_gaps');
      assert.equal(r.totals.attempts.reviewed_attempt_count,2);
      assert.equal(r.totals.attempts.reviewed_without_unique_grade_count,2);
      assert.equal(r.totals.opportunities.planned_opportunity_count,4);
      assert.equal(r.totals.opportunities.no_retained_attempt_count,2);
      assert(r.attempts.every(a=>a.issues.includes('reviewed_attempt_archive_missing')));
      assert.equal(r.existing_declared_pilot_decision,(await session.derive(f.state)).delivery_report.decision);
    }],
    ['original grade packet reconciles but custody missing remains distinct',async()=>{
      const f=await fixture(),r=await run(f.inputs);
      assert.equal(r.audit_status,'custody_review_required');
      assert.equal(r.totals.attempts.reviewed_unique_grade_reconciled_count,2);
      assert.equal(r.totals.attempts.reviewed_native_custody_count,0);
      assert.equal(r.totals.attempts.declared_usable_without_dual_custody_consistency_count,2);
      assert(r.attempts.every(a=>a.issues.includes('native_custody_missing')&&a.issues.includes('source_custody_missing')));
    }],
    ['partial custody remains measured per retained attempt and arm',async()=>{
      const f=await fixture();f.inputs.custody=await f.addCustody(['owg']);
      const r=await run(f.inputs);
      assert.equal(r.arms.native.attempts.reviewed_dual_custody_consistency_count,0);
      assert.equal(r.arms.owg.attempts.reviewed_dual_custody_consistency_count,1);
      assert.equal(find(r,'owg').retained_dual_custody_consistency,true);
      assert.equal(find(r,'native').retained_dual_custody_consistency,false);
    }],
    ['pending grades not applied remain pending and cannot become usable',async()=>{
      const f=await fixture({pending:true}),r=await run(f.inputs);
      assert.equal(r.audit_status,'no_reviewed_attempts');
      assert.equal(r.totals.attempts.review_pending_attempt_count,2);
      assert.equal(r.archive_review_states.grade_not_applied,2);
      assert(r.attempts.every(a=>a.declared_usable_skill===null&&a.issues.includes('reviewed_grade_not_applied')));
    }],
    ['explicit missing and unresolved returns are retained',async()=>{
      const f=await fixture({pending:true}),none={...f.archive,returned:null,return_pin:null};
      const missing=await run({...f.inputs,archives:[none]});
      assert.equal(missing.archive_review_states.return_missing,2);
      const unresolved=await f.archiveFor(f.packet,f.key,true);
      const r=await run({...f.inputs,archives:[unresolved]});
      assert.equal(r.archive_review_states.unresolved_grade,2);
      assert(r.attempts.every(a=>a.issues.includes('review_grade_unresolved')));
    }],
    ['historical unresolved packet does not erase later uniquely matching grade',async()=>{
      const f=await fully(),old=await extra(f,{unresolved:true});
      const r=await run({...f.inputs,archives:[old,f.archive]});
      assert.equal(r.archive_review_states.unresolved_grade,2);
      assert.equal(r.totals.attempts.reviewed_unique_grade_reconciled_count,2);
      assert.equal(r.totals.attempts.reviewed_dual_custody_consistency_count,2);
      assert(r.attempts.every(a=>!a.issues.includes('review_grade_unresolved')));
    }],
    ['duplicate matching applied grade history is ambiguous, not double counted',async()=>{
      const f=await fully(),dup=await extra(f),r=await run({...f.inputs,archives:[f.archive,dup]});
      assert.equal(r.archive_review_states.reviewed_grade_matches,4);
      assert.equal(r.totals.attempts.reviewed_attempt_count,2);
      assert.equal(r.totals.attempts.reviewed_unique_grade_reconciled_count,0);
      assert(r.attempts.every(a=>a.issues.includes('multiple_matching_grade_archives')));
    }],
    ['contradictory independent grade archive is surfaced without rewriting the ledger',async()=>{
      const f=await fully(),other=await extra(f,{overrides:{source_outcome_met:false}});
      const r=await run({...f.inputs,archives:[f.archive,other]});
      assert.equal(r.archive_review_states.reviewed_grade_differs,2);
      assert.equal(r.totals.attempts.reviewed_unique_grade_reconciled_count,0);
      assert(r.attempts.every(a=>a.issues.includes('additional_reviewed_grade_differs')&&a.declared_source_outcome===true));
      assert.equal(r.automatic_grade_performed,false);
    }],
    ['only mismatching reviewed grade does not reconcile',async()=>{
      const f=await fixture(),other=await extra(f,{reviewer:'different_reviewer'});
      const r=await run({...f.inputs,archives:[other]});
      assert.equal(r.archive_review_states.reviewed_grade_differs,2);
      assert(r.attempts.every(a=>a.issues.includes('reviewed_attempt_grade_differs')));
    }],
    ['repeated exact source export is flagged across full frozen population even without archives',async()=>{
      const f=await fixture({reuseSource:true}),r=await run({...f.inputs,archives:[]});
      assert.equal(r.repeated_artifacts.source_check_reused_across_attempts.length,1);
      assert.equal(r.repeated_artifacts.source_check_reused_across_attempts[0].attempt_ids.length,2);
      assert(r.attempts.every(a=>a.issues.includes('source_check_reused_across_attempts')));
    }],
    ['observed native deviation and positive no-wrong-action grade remain separate',async()=>{
      const f=await fully({deviation:'owg'}),r=await run(f.inputs),row=find(r,'owg');
      assert(row.issues.includes('native_observed_deviations'));
      assert(row.issues.includes('grade_no_wrong_action_with_observed_deviation'));
      assert.equal(row.declared_wrong_action,false);
      assert.equal(row.retained_dual_custody_consistency,false);
    }],
    ['unknown retained source operation conflicts with positive grade only as review flag',async()=>{
      const f=await fully({sourceUnknown:'owg'}),r=await run(f.inputs),row=find(r,'owg');
      assert(row.issues.includes('source_operation_not_established'));
      assert(row.issues.includes('grade_source_positive_without_reported_operation'));
      assert.equal(row.declared_source_outcome,true);
      assert.equal(row.retained_dual_custody_consistency,false);
    }],
    ['stale source and missing native originals are retained distinctly',async()=>{
      const f=await fully({sourceStale:'owg',missingOriginal:'native'}),r=await run(f.inputs);
      assert(find(r,'native').issues.includes('native_original_artifacts_missing'));
      assert(find(r,'owg').issues.includes('source_reference_needs_review'));
      assert.equal(r.totals.attempts.reviewed_dual_custody_consistency_count,0);
    }],
    ['unavailable optional baseline and unclosed inventory do not change grade',async()=>{
      const f=await fully({noBaseline:true,openInventory:true}),r=await run(f.inputs);
      assert(r.attempts.every(a=>a.issues.includes('source_baseline_not_supplied')&&a.issues.includes('attempt_inventory_not_closed')));
      assert.equal(r.totals.opportunities.incomplete_attempt_inventory_opportunity_count,4);
      assert.equal(r.totals.attempts.declared_usable_attempt_count,2);
    }],
    ['foreign private mapping or changed pending attempt pin refused even when repinned',async()=>{
      const f=await fixture();
      const bad=await repin(f.key,'key_sha256',{mapping:[{...f.key.mapping[0],pending_attempt_sha256:p(0)},f.key.mapping[1]]});
      await assert.rejects(()=>run({...f.inputs,archives:[{...f.archive,key:bad,key_pin:bad.key_sha256}]}));
      const foreign=await repin(f.key,'key_sha256',{plan_sha256:p(0)});
      await assert.rejects(()=>run({...f.inputs,archives:[{...f.archive,key:foreign,key_pin:foreign.key_sha256}]}));
    }],
    ['duplicate archive and foreign custody item refused',async()=>{
      const f=await fully();
      await assert.rejects(()=>run({...f.inputs,archives:[f.archive,f.archive]}));
      await assert.rejects(()=>run({...f.inputs,custody:[f.inputs.custody[0],f.inputs.custody[0]]}));
      await assert.rejects(()=>run({...f.inputs,custody:[{...f.inputs.custody[0],blind_id:'unknown'}]}));
      await assert.rejects(()=>run({...f.inputs,archives:[]}));
    }],
    ['audit order invariant and private checkpoint roundtrip',async()=>{
      const f=await fully(),r=await run(f.inputs);
      const reordered=await run({...f.inputs,custody:f.inputs.custody.slice().reverse()});
      assert.equal(reordered.audit_sha256,r.audit_sha256);
      const cp=await audit.makeAuditCheckpoint(f.inputs,true),restored=await audit.restoreAuditCheckpoint(cp,cp.checkpoint_sha256,true);
      assert.equal(restored.audit.audit_sha256,r.audit_sha256);
      assert.equal(restored.approval_restored,false);
      assert.equal(cp.contains_private_study_truth,true);
      await assert.rejects(()=>audit.restoreAuditCheckpoint(cp,p(0),true));
      const tampered=await repin(cp,'checkpoint_sha256',{approval_restored:true});
      await assert.rejects(()=>audit.restoreAuditCheckpoint(tampered,tampered.checkpoint_sha256,true));
    }],
    ['minimized management brief omits private identities and retains limitations',async()=>{
      const f=await fully(),brief=await audit.makeAuditBrief(f.inputs,true);
      function stringValues(v){return typeof v==='string'?[v]:v&&typeof v==='object'?Object.values(v).flatMap(stringValues):[];}
      const values=stringValues(brief);
      for(const secret of ['private_team','private_unit','private_truth','private_native_operator','private_owg_operator','try_native','try_owg','original_blind_','delivery_reviewer','Private reference truth'])assert(!values.some(v=>v.includes(secret)));
      assert.equal(brief.totals.attempts.reviewed_attempt_count,2);
      assert.equal(brief.private_identifiers_included,false);
      assert.equal(brief.deployment_authorized,false);
      await audit.verifyAuditBrief(brief,brief.brief_sha256,f.inputs);
      const bad=await repin(brief,'brief_sha256',{execution_authorized:true});
      await assert.rejects(()=>audit.verifyAuditBrief(bad,bad.brief_sha256,f.inputs));
    }],
    ['private archive envelope preserves original pinned packet, key and grade',async()=>{
      const f=await fixture(),doc=await audit.makeArchiveDocument(f.archive,true);
      const restored=await audit.restoreArchiveDocument(doc,doc.archive_sha256,true);
      assert.equal(s.canonical(restored),s.canonical(f.archive));
      assert.equal(doc.contains_private_mapping,true);
      assert.equal(doc.external_sharing_authorized,false);
      await assert.rejects(()=>audit.makeArchiveDocument(f.archive,false));
    }],
    ['bulk intake independently pinned complete files, unordered filenames',async()=>{
      const f=await fully(),inv=await intake.inventoryFromArchives(f.inputs.archives,f.inputs.custody,true),files=await filesFor(f);
      const coverage=await intake.inspectFileCoverage(inv,inv.inventory_sha256,files.slice().reverse());
      assert.equal(coverage.expected_count,9);assert.equal(coverage.matched_count,9);
      assert.equal(coverage.all_documents_present,true);
      const assembled=await intake.assembleAuditInputs(inv,inv.inventory_sha256,files.slice().reverse(),true);
      const result=await run({...f.inputs,archives:assembled.archives,custody:assembled.custody});
      assert.equal(result.audit_sha256,(await run(f.inputs)).audit_sha256);
    }],
    ['bulk missing, unlisted, duplicate and changed documents refuse exact assembly',async()=>{
      const f=await fixture(),inv=await intake.inventoryFromArchives(f.inputs.archives,[],true),files=await filesFor(f);
      const incomplete=await intake.inspectFileCoverage(inv,inv.inventory_sha256,files.slice(1));
      assert.equal(incomplete.missing_count,1);assert.equal(incomplete.all_documents_present,false);
      await assert.rejects(()=>intake.assembleAuditInputs(inv,inv.inventory_sha256,files.slice(1),true));
      await assert.rejects(()=>intake.inspectFileCoverage(inv,inv.inventory_sha256,[files[0],files[0]]));
      await assert.rejects(()=>intake.inspectFileCoverage(inv,inv.inventory_sha256,[file('other.json',{format:'unknown'})]));
      await assert.rejects(()=>intake.inspectFileCoverage(inv,inv.inventory_sha256,[file('packet.json',{...f.packet,execution_authorized:true})]));
      await assert.rejects(()=>intake.inspectFileCoverage(inv,p(0),files));
    }],
    ['portable private archive accepted only under independent inventory pin',async()=>{
      const f=await fixture(),portable=await intake.portableArchiveFile(f.archive,true);
      const inv=await intake.makeInventory({archives:[portable.inventory_row],custody:[]},true);
      const result=await intake.assembleAuditInputs(inv,inv.inventory_sha256,[file('archive.json',portable.document)],true);
      assert.equal(s.canonical(result.archives),s.canonical(f.inputs.archives));
      const wrong=await intake.makeInventory({archives:[{...portable.inventory_row,packet_pin:p(0)}],custody:[]},true);
      await assert.rejects(()=>intake.assembleAuditInputs(wrong,wrong.inventory_sha256,[file('archive.json',portable.document)],true));
    }],
    ['retained inventory duplicate and invalid custody rows refused',async()=>{
      const f=await fully(),inv=await intake.inventoryFromArchives(f.inputs.archives,f.inputs.custody,true);
      await assert.rejects(()=>intake.makeInventory({archives:[inv.archives[0],inv.archives[0]],custody:[]},true));
      await assert.rejects(()=>intake.makeInventory({archives:inv.archives,custody:[{...inv.custody[0],native_binding_pin:null}]},true));
      await assert.rejects(()=>intake.makeInventory({archives:inv.archives,custody:[{...inv.custody[0],packet_pin:p(0)}]},true));
      const bad=await repin(inv,'inventory_sha256',{execution_authorized:true});
      await assert.rejects(()=>intake.inspectInventory(bad,bad.inventory_sha256));
    }],
    ['remediation includes every audit issue and keeps original outcomes unchanged',async()=>{
      const f=await fixture(),inputs={...f.inputs,archives:[]},t=await remediation.remediationTemplate(inputs,true);
      assert.equal(t.items.length,t.audit.attempts.reduce((n,a)=>n+a.issues.length,0));
      assert(t.items.some(i=>i.priority==='urgent_review'&&i.category==='grade_lineage'));
      const rows=t.dispositions.map((r,i)=>i===0?{...r,disposition:'independently_reviewed',owner_id:'review_owner',review_record_sha256:p(1)}:r);
      const handoff=await remediation.makeRemediation(inputs,rows,true);
      assert.equal(handoff.summary.disposition_counts.independently_reviewed,1);
      assert.equal(handoff.issues_resolved_verified,false);assert.equal(handoff.original_audit_modified,false);
      assert.equal(handoff.automatic_grade_performed,false);
      await remediation.verifyRemediation(handoff,handoff.remediation_sha256,inputs);
      await assert.rejects(()=>remediation.makeRemediation(inputs,rows.slice(1),true));
    }],
    ['remediation assignment cannot declare reviewed without original review record pin',async()=>{
      const f=await fixture(),t=await remediation.remediationTemplate(f.inputs,true),rows=clone(t.dispositions);
      rows[0]={...rows[0],disposition:'independently_reviewed',owner_id:'owner',review_record_sha256:null};
      await assert.rejects(()=>remediation.makeRemediation(f.inputs,rows,true));
      rows[0]={...rows[0],disposition:'waiting_for_original',owner_id:'owner',review_record_sha256:p(1)};
      await assert.rejects(()=>remediation.makeRemediation(f.inputs,rows,true));
    }],
    ['prior remediation owner suggestion never carries a completed review forward',async()=>{
      const f=await fixture(),prior={...f.inputs,archives:[]},t=await remediation.remediationTemplate(prior,true);
      const rows=t.dispositions.map(r=>({...r,disposition:'independently_reviewed',owner_id:'review_owner',review_record_sha256:p(1)}));
      const saved=await remediation.makeRemediation(prior,rows,true);
      const next=await remediation.suggestPriorAssignments(saved,saved.remediation_sha256,prior,f.inputs,true);
      assert.equal(next.completed_reviews_carried_forward,false);
      assert(next.suggested_dispositions.every(r=>r.review_record_sha256===null));
      assert(next.suggested_dispositions.some(r=>r.disposition==='assigned_for_review'));
    }],
    ['whole audit rejects changed checkpoint pin, wrong report stage and unconfirmed request',async()=>{
      const f=await fixture();
      await assert.rejects(()=>run({...f.inputs,studyCheckpointPin:p(0)}));
      await assert.rejects(()=>audit.auditStudy({...f.inputs,confirmed:false}));
      const state=await session.begin(f.plan,f.plan.plan_sha256),cp=await session.checkpoint(state,true);
      await assert.rejects(()=>run({...f.inputs,studyCheckpoint:cp,studyCheckpointPin:cp.checkpoint_sha256}));
    }]
  ];
}
for(const [name,fn] of deliveryAuditCases({s,d,o,session,a,audit,intake,remediation,native,source,createObserver,sha,assert}))test(name,fn);
