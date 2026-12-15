import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash,webcrypto} from 'node:crypto';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as o from '../../dashboard/implementation_delivery_operator.js';
import * as session from '../../dashboard/implementation_delivery_session.js';
import * as measurement from '../../dashboard/implementation_delivery_measurement.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const sha=text=>createHash('sha256').update(text,'utf8').digest('hex');

export function measurementCases({s,d,o,session,measurement,sha,assert}){
  const p=n=>n.toString(16).repeat(64),clone=x=>JSON.parse(s.canonical(x)),enc=new TextEncoder();
  function file(name,value,raw=false){
    const text=raw?value:s.canonical(value)+'\n',bytes=enc.encode(text);
    return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.slice().buffer,sha:sha(text)};
  }
  async function fixture(){
    const unit={unit_id:'private_unit',team_id:'private_team',workflow_family:'invoice',source_state_sha256:p(1),
      documentation_sha256:p(2),connector_scope_sha256:p(3),task_sha256:p(4),model_id:'fixture_model',
      model_settings_sha256:p(5),review_rubric_sha256:p(6),consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),
      operators:{native:'native_operator',owg:'owg_operator'},
      truth:[{truth_id:'truth_1',importance:'critical',evidence_sha256:p(9),description:'Private reference'},
        {truth_id:'truth_2',importance:'standard',evidence_sha256:p(10),description:'Private second reference'}]};
    const plan=await s.freezeStudy({study_id:'private_study',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[unit]},true);
    const protocolSpec=d.protocolTemplate(plan,100,100);
    Object.assign(protocolSpec,{acceptance_rubric_sha256:p(11),labor_policy_sha256:p(12),cost_policy_sha256:p(13)});
    const protocol=await d.freezeProtocol(plan,plan.plan_sha256,protocolSpec,true);
    let state=await session.begin(plan,plan.plan_sha256);
    state=await session.setProtocol(state,protocol,protocol.protocol_sha256);
    for(const arm of s.ARMS){
      const order=await o.makeWorkOrder(plan,plan.plan_sha256,protocol,protocol.protocol_sha256,unit.unit_id,arm,true);
      const ret=o.workReturnTemplate(order);ret.request_sha256=p(12);ret.output_sha256=p(13);ret.assigned_context_only_declared=true;
      ret.scope_artifacts_matched_declared=Object.fromEntries(Object.keys(ret.scope_artifacts_matched_declared).map(k=>[k,true]));
      ret.candidates=[{candidate_id:'candidate',description:'Proposed candidate',output_sha256:p(14)}];
      const returned=await o.makeWorkReturn(order,order.order_sha256,ret,true);
      state=await session.setReturn(state,{work_order:order,order_sha256:order.order_sha256,work_return:returned,return_sha256:returned.return_sha256},returned.return_sha256);
    }
    state=await session.generateBlind(state,true);
    const packet=state.blind_packet,grades=[];
    for(const item of packet.items)grades.push(await o.makeGrade(packet,packet.packet_sha256,item.blind_id,'discovery_reviewer','matched','truth_1',p(15)));
    const gradeReturn=await o.makeGradeReturn(packet,packet.packet_sha256,'discovery_reviewer',grades,true);
    state=await session.setGrades(state,gradeReturn,gradeReturn.grades_sha256);
    const derived=await session.derive(state),basis=derived.basis,reviewPin=derived.discovery_review.review_sha256;
    const draft=d.ledgerTemplate(plan,derived.discovery_review);
    const timesheet=file('timesheet.txt','PRIVATE synthetic timesheet data',true),invoice=file('invoice.txt','PRIVATE synthetic invoice',true),
      estimate=file('estimate.txt','PRIVATE estimate data',true);
    for(const arm of s.ARMS){
      const row=draft.delivery.find(r=>r.arm===arm&&r.truth_id==='truth_1');
      Object.assign(row,{status:'review_pending',candidate_id:'candidate',candidate_output_sha256:p(14),attempts:[
        {attempt_id:'try_'+arm,started_minute:110,finished_minute:120,status:'review_pending',skill_sha256:p(1)}]});
      const c=draft.coverage.find(r=>r.arm===arm);c.window_closed_declared=true;
      draft.labor.push({interval_id:'labor_'+arm,unit_id:unit.unit_id,arm,actor_id:unit.operators[arm],truth_id:'truth_1',
        phase:'skill_authoring',start_minute:100,end_minute:arm==='native'?140:120,evidence_sha256:timesheet.sha});
    }
    draft.nonlabor.push(
      {receipt_id:'cost_native',unit_id:unit.unit_id,arm:'native',truth_id:'truth_1',category:'model',currency:'SEK',
        minor_units:200,basis:'billed',source_sha256:invoice.sha,recorded_minute:125},
      {receipt_id:'cost_owg',unit_id:unit.unit_id,arm:'owg',truth_id:'truth_1',category:'model',currency:'SEK',
        minor_units:100,basis:'allocated',source_sha256:invoice.sha,recorded_minute:125},
      {receipt_id:'estimate_owg',unit_id:unit.unit_id,arm:'owg',truth_id:null,category:'tool',currency:'SEK',
        minor_units:25,basis:'estimated',source_sha256:estimate.sha,recorded_minute:130},
      {receipt_id:'zero_native',unit_id:unit.unit_id,arm:'native',truth_id:null,category:'tool',currency:'SEK',
        minor_units:0,basis:'declared_zero',source_sha256:null,recorded_minute:130});
    draft.shared_nonlabor.push({receipt_id:'shared_owg',arm:'owg',category:'platform',currency:'SEK',
      minor_units:50,basis:'allocated',source_sha256:invoice.sha});
    const scopes=[...s.ARMS.flatMap(arm=>['attempt','labor','nonlabor'].map(kind=>({kind,unit_id:unit.unit_id,arm}))),
      ...s.ARMS.map(arm=>({kind:'shared_nonlabor',unit_id:null,arm}))];
    return {plan,protocol,state,basis,reviewPin,draft,scopes,timesheet,invoice,estimate};
  }
  function args(f,draft,scope){return {basis:f.basis,reviewPin:f.reviewPin,protocol:f.protocol,protocolPin:f.protocol.protocol_sha256,draft,scope};}
  async function prepare(f,draft,scope){
    return measurement.prepareDraftInventory({...args(f,draft,scope),confirmed:true});
  }
  async function freeze(f,draft){
    const state=await session.freezeLedgerSpec(f.state,draft);
    return session.checkpoint(state,true);
  }
  async function all(f){
    let draft=clone(f.draft),files=[];
    for(const scope of f.scopes){
      const prepared=await prepare(f,draft,scope),original=file(scope.kind+'-'+scope.arm+'.json',prepared.document);
      assert.equal(original.sha,prepared.file_sha256);
      draft=measurement.attachInventoryPin(draft,scope,f.plan,prepared.file_sha256,true);files.push(original);
    }
    return {draft,files,checkpoint:await freeze(f,draft)};
  }
  function inspect(cp,inventoryFiles=[],sourceFiles=[]){
    return measurement.inspectMeasurement({studyCheckpoint:cp,studyCheckpointPin:cp.checkpoint_sha256,inventoryFiles,sourceFiles,confirmed:true});
  }
  const scopeRow=(r,kind,arm)=>r.scopes.find(x=>x.scope.kind===kind&&x.scope.arm===arm);
  return [
    ['all exact standard inventory scopes match frozen ledger; original byte pins and no authority',async()=>{
      const f=await fixture(),prepared=await all(f),r=await inspect(prepared.checkpoint,prepared.files,[f.timesheet,f.invoice,f.estimate]);
      assert.equal(r.total.inventory.scope_count,8);
      assert.equal(r.total.inventory.declared_complete_scope_count,8);
      assert.equal(r.total.inventory.exact_standard_inventory_scope_count,8);
      assert.equal(r.supplied_inventory_file_count,8);
      assert.equal(r.expected_distinct_inventory_file_count,8);
      assert.equal(r.supplied_source_file_count,3);
      assert.equal(r.total.sources.labor.declared_minutes,60);
      assert.equal(r.total.sources.labor.original_matched_minutes,60);
      assert.equal(r.total.sources.combined_nonlabor.declared_minor_units,375);
      assert.equal(r.total.sources.combined_nonlabor.original_matched_minor_units,375);
      assert.equal(r.total.sources.shared_nonlabor.declared_minor_units,50);
      assert.equal(r.total.sources.combined_nonlabor.by_basis.billed.declared_minor_units,200);
      assert.equal(r.total.sources.combined_nonlabor.by_basis.allocated.declared_minor_units,150);
      assert.equal(r.total.sources.combined_nonlabor.by_basis.estimated.declared_minor_units,25);
      assert.equal(r.total.sources.source_status_counts.no_source_pin,1);
      assert.equal(r.original_delivery_report_modified,false);
      for(const field of ['actual_time_worked_verified','billing_truth_verified','source_authenticity_verified',
        'actual_inventory_completeness_verified','allocation_correctness_verified','causal_effect_verified','realized_savings_verified',
        'execution_authorized','deployment_authorized','external_sharing_authorized'])assert.equal(r[field],false);
      await measurement.verifyMeasurement(r,r.inspection_sha256,{studyCheckpoint:prepared.checkpoint,
        studyCheckpointPin:prepared.checkpoint.checkpoint_sha256,inventoryFiles:prepared.files,sourceFiles:[f.timesheet,f.invoice,f.estimate]});
      assert(!s.canonical(r).includes('PRIVATE synthetic invoice'));
      assert(!s.canonical(r).includes('PRIVATE synthetic timesheet data'));
    }],
    ['empty selected originals retains full frozen denominator and missing source evidence',async()=>{
      const f=await fixture(),prepared=await all(f),r=await inspect(prepared.checkpoint);
      assert.equal(r.total.inventory.status_counts.original_not_supplied,8);
      assert.equal(r.total.sources.source_status_counts.original_not_supplied,6);
      assert.equal(r.total.sources.labor.declared_minutes,60);
      assert.equal(r.total.sources.labor.original_matched_minutes,0);
      assert.equal(r.total.sources.combined_nonlabor.declared_minor_units,375);
      assert.equal(r.total.sources.combined_nonlabor.original_matched_minor_units,0);
    }],
    ['no completeness declaration remains explicit even though retained rows exist',async()=>{
      const f=await fixture(),cp=await freeze(f,f.draft),r=await inspect(cp,[],[f.timesheet]);
      assert.equal(r.total.inventory.status_counts.not_declared_complete,8);
      assert.equal(r.total.inventory.declared_complete_scope_count,0);
      assert.equal(r.total.sources.labor.original_matched_minutes,60);
      assert.equal(r.total.sources.combined_nonlabor.original_matched_minor_units,0);
    }],
    ['exact original inventory becomes structurally mismatched after frozen ledger row changes',async()=>{
      const f=await fixture(),prepared=await all(f),draft=clone(prepared.draft);
      draft.labor.find(r=>r.arm==='owg').end_minute=130;
      const cp=await freeze(f,draft),r=await inspect(cp,prepared.files);
      const labor=scopeRow(r,'labor','owg');
      assert.equal(labor.inspection_status,'standard_inventory_mismatch');
      assert.equal(labor.original_file_bytes_matched,true);
      assert.equal(labor.exact_declared_row_summary.declared_minutes,30);
      assert.equal(r.total.inventory.status_counts.standard_inventory_matches,7);
    }],
    ['opaque original inventory remains uninterpreted, not a standardized row match',async()=>{
      const f=await fixture(),external=file('external-timesheet.csv','private original csv file',true);
      const scope=f.scopes.find(r=>r.kind==='labor'&&r.arm==='native');
      const draft=measurement.attachInventoryPin(f.draft,scope,f.plan,external.sha,true),cp=await freeze(f,draft);
      const r=await inspect(cp,[external]);
      assert.equal(scopeRow(r,'labor','native').inspection_status,'exact_uninterpreted_inventory');
      assert.equal(scopeRow(r,'labor','native').original_file_bytes_matched,true);
      assert.equal(r.total.inventory.exact_standard_inventory_scope_count,0);
    }],
    ['standard inventory with forged authority or another scope is mismatched even with frozen exact bytes',async()=>{
      const f=await fixture(),scope=f.scopes.find(r=>r.kind==='labor'&&r.arm==='native'),data=await prepare(f,f.draft,scope);
      const body=Object.fromEntries(Object.entries(data.document).filter(([k])=>k!=='inventory_sha256'));
      const tampered={...body,billing_truth_verified:true};
      const forged={...tampered,inventory_sha256:await s.digest(tampered)},original=file('forged.json',forged);
      const draft=measurement.attachInventoryPin(f.draft,scope,f.plan,original.sha,true),r=await inspect(await freeze(f,draft),[original]);
      assert.equal(scopeRow(r,'labor','native').inspection_status,'standard_inventory_mismatch');
      const other=f.scopes.find(r=>r.kind==='labor'&&r.arm==='owg');
      const cross=measurement.attachInventoryPin(f.draft,other,f.plan,data.file_sha256,true);
      const r2=await inspect(await freeze(f,cross),[file('native.json',data.document)]);
      assert.equal(scopeRow(r2,'labor','owg').inspection_status,'standard_inventory_mismatch');
    }],
    ['attempt standard inventory includes each planned reference, including absent ledger row',async()=>{
      const f=await fixture(),draft=clone(f.draft);
      draft.delivery=draft.delivery.filter(r=>!(r.arm==='owg'&&r.truth_id==='truth_2'));
      const scope=f.scopes.find(r=>r.kind==='attempt'&&r.arm==='owg'),p=await prepare(f,draft,scope);
      assert.equal(p.document.rows.length,2);
      const omitted=p.document.rows.find(r=>r.row_id==='truth_2');
      assert.equal(omitted.row_present,false);
      assert.equal(omitted.row_sha256,null);
      assert.equal(omitted.disposition,'not_recorded');
      assert.equal(p.document.summary.planned_opportunity_count,2);
      assert.equal(p.document.summary.retained_opportunity_row_count,1);
      assert.equal(p.document.summary.unfinished_or_pending_attempt_count,1);
      const next=measurement.attachInventoryPin(draft,scope,f.plan,p.file_sha256,true);
      const r=await inspect(await freeze(f,next),[file('attempt.json',p.document)]);
      assert.equal(scopeRow(r,'attempt','owg').inspection_status,'standard_inventory_matches');
    }],
    ['source evidence coverage is amount-weighted by basis but does not verify billing',async()=>{
      const f=await fixture(),p=await all(f),r=await inspect(p.checkpoint,p.files,[f.invoice]);
      const combined=r.total.sources.combined_nonlabor;
      assert.equal(combined.declared_minor_units,375);
      assert.equal(combined.original_matched_minor_units,350);
      assert.equal(combined.by_basis.billed.original_matched_minor_units,200);
      assert.equal(combined.by_basis.allocated.original_matched_minor_units,150);
      assert.equal(combined.by_basis.estimated.original_matched_minor_units,0);
      assert.equal(r.billing_truth_verified,false);
      assert.equal(r.arms.native.sources.combined_nonlabor.declared_minor_units,200);
      assert.equal(r.arms.owg.sources.combined_nonlabor.declared_minor_units,175);
    }],
    ['repeated source evidence groups retain distinct row scopes without claiming duplicate charges',async()=>{
      const f=await fixture(),p=await all(f),r=await inspect(p.checkpoint,p.files,[f.invoice,f.timesheet]);
      assert.equal(r.repeated_source_artifacts.length,2);
      const invoice=r.repeated_source_artifacts.find(x=>x.source_file_sha256===f.invoice.sha);
      assert.equal(invoice.rows.length,3);
      assert(invoice.rows.some(x=>x.kind==='shared_nonlabor'));
      const time=r.repeated_source_artifacts.find(x=>x.source_file_sha256===f.timesheet.sha);
      assert.equal(time.rows.length,2);
      assert.equal(r.allocation_correctness_verified,false);
    }],
    ['original raw byte mismatch, duplicate original and unknown file rejected',async()=>{
      const f=await fixture(),p=await all(f);
      await assert.rejects(()=>inspect(p.checkpoint,[file('wrong.json','unknown',true)]));
      await assert.rejects(()=>inspect(p.checkpoint,[p.files[0],p.files[0]]));
      await assert.rejects(()=>inspect(p.checkpoint,p.files,[f.invoice,f.invoice]));
      await assert.rejects(()=>inspect(p.checkpoint,p.files,[file('changed.txt','changed invoice',true)]));
    }],
    ['exact original file bytes cannot be replaced with reserialized standard JSON',async()=>{
      const f=await fixture(),scope=f.scopes[0],p=await prepare(f,f.draft,scope);
      const draft=measurement.attachInventoryPin(f.draft,scope,f.plan,p.file_sha256,true),cp=await freeze(f,draft);
      await assert.rejects(()=>inspect(cp,[file('reformatted.json',JSON.stringify(p.document,null,2),true)]));
      const r=await inspect(cp,[file('original.json',p.document)]);
      assert.equal(scopeRow(r,'attempt','native').inspection_status,'standard_inventory_matches');
    }],
    ['preparation requires explicitly closed unit scope and does not change original draft',async()=>{
      const f=await fixture(),scope=f.scopes[0],draft=clone(f.draft);
      draft.coverage.find(r=>r.arm==='native').window_closed_declared=false;
      await assert.rejects(()=>prepare(f,draft,scope));
      await assert.rejects(()=>measurement.prepareDraftInventory({...args(f,f.draft,scope),confirmed:false}));
      const shared=f.scopes.find(r=>r.kind==='shared_nonlabor'&&r.arm==='native');
      const p=await prepare(f,draft,shared);
      assert.equal(p.document.summary.receipt_count,0);
      assert.equal(p.actual_inventory_completeness_verified,false);
      const original=s.canonical(f.draft);
      const p2=await prepare(f,f.draft,scope);
      assert.equal(s.canonical(f.draft),original);
      const next=measurement.attachInventoryPin(f.draft,scope,f.plan,p2.file_sha256,true);
      assert.equal(s.canonical(f.draft),original);
      assert.equal(next.coverage.find(r=>r.arm==='native').attempt_inventory_complete_declared,true);
      assert.equal(next.coverage.find(r=>r.arm==='native').labor_complete_declared,false);
      assert.throws(()=>measurement.attachInventoryPin(f.draft,scope,f.plan,p2.file_sha256,false));
    }],
    ['draft selected row changes invalidate prepared inventory and unrelated scope preserves selected hash',async()=>{
      const f=await fixture(),scope=f.scopes.find(r=>r.kind==='labor'&&r.arm==='native'),p=await prepare(f,f.draft,scope);
      await measurement.verifyDraftInventory(p,args(f,f.draft,scope));
      const changed=clone(f.draft);changed.labor.find(r=>r.arm==='native').end_minute=150;
      await assert.rejects(()=>measurement.verifyDraftInventory(p,args(f,changed,scope)));
      const unrelated=clone(f.draft);unrelated.nonlabor.find(r=>r.receipt_id==='cost_owg').minor_units=150;
      await measurement.verifyDraftInventory(p,args(f,unrelated,scope));
    }],
    ['invalid actual measurement row is not hidden by normalized completeness flags',async()=>{
      const f=await fixture(),draft=clone(f.draft);draft.labor[0].end_minute=99;
      await assert.rejects(()=>prepare(f,draft,f.scopes[0]));
      const bad=clone(f.draft);bad.nonlabor[0].minor_units=-1;
      await assert.rejects(()=>prepare(f,bad,f.scopes[0]));
    }],
    ['aggregate file budgets reject oversized selections without reading',async()=>{
      const f=await fixture(),cp=await freeze(f,f.draft);let reads=0;
      const oversized={name:'huge',size:8*1024*1024+1,arrayBuffer:async()=>{reads++;throw Error('must not read');}};
      await assert.rejects(()=>inspect(cp,[],[oversized]));
      assert.equal(reads,0);
      await assert.rejects(()=>inspect(cp,new Array(1001).fill(oversized)));
      assert.equal(reads,0);
    }],
    ['inspection exact checkpoint pin and explicit confirmation required; report recomputation rejects tampering',async()=>{
      const f=await fixture(),prepared=await all(f),r=await inspect(prepared.checkpoint,prepared.files,[f.invoice]);
      const inputs={studyCheckpoint:prepared.checkpoint,studyCheckpointPin:prepared.checkpoint.checkpoint_sha256,inventoryFiles:prepared.files,sourceFiles:[f.invoice]};
      await assert.rejects(()=>measurement.inspectMeasurement({...inputs,studyCheckpointPin:p(0),confirmed:true}));
      await assert.rejects(()=>measurement.inspectMeasurement({...inputs,confirmed:false}));
      const body=Object.fromEntries(Object.entries(r).filter(([k])=>k!=='inspection_sha256'));
      const changed={...body,billing_truth_verified:true},tampered={...changed,inspection_sha256:await s.digest(changed)};
      await assert.rejects(()=>measurement.verifyMeasurement(tampered,tampered.inspection_sha256,inputs));
      await assert.rejects(()=>measurement.verifyMeasurement(r,r.inspection_sha256,{...inputs,sourceFiles:[]}));
    }]
  ];
}
for(const [name,fn] of measurementCases({s,d,o,session,measurement,sha,assert}))test(name,fn);
