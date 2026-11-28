import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as o from '../../dashboard/implementation_delivery_operator.js';
const p=n=>n.toString(16).repeat(64);
async function fixture(){
 const plan=await s.freezeStudy({study_id:'pilot',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[
 {unit_id:'u1',team_id:'team',workflow_family:'invoice',source_state_sha256:p(1),documentation_sha256:p(2),
 connector_scope_sha256:p(3),task_sha256:p(4),model_id:'model',model_settings_sha256:p(5),review_rubric_sha256:p(6),
 consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),operators:{native:'op1',owg:'op2'},truth:[
 {truth_id:'t1',importance:'critical',evidence_sha256:p(8),description:'Private reference truth'}]}]},true);
 const spec=d.protocolTemplate(plan,100,100);Object.assign(spec,{acceptance_rubric_sha256:p(9),labor_policy_sha256:p(10),cost_policy_sha256:p(11)});
 const protocol=await d.freezeProtocol(plan,plan.plan_sha256,spec,true);
 const order=await o.makeWorkOrder(plan,plan.plan_sha256,protocol,protocol.protocol_sha256,'u1','owg',true);
 const ret=o.workReturnTemplate(order);ret.request_sha256=p(12);ret.output_sha256=p(13);
 ret.assigned_context_only_declared=true;
 ret.scope_artifacts_matched_declared=Object.fromEntries(Object.keys(ret.scope_artifacts_matched_declared).map(k=>[k,true]));
 ret.candidates=[{candidate_id:'c1',description:'Proposed candidate',output_sha256:p(14)}];
 return {plan,protocol,order,ret};
}
async function bundle(f){
 const value=await o.makeWorkReturn(f.order,f.order.order_sha256,f.ret,true);
 return {work_order:f.order,order_sha256:f.order.order_sha256,work_return:value,return_sha256:value.return_sha256};
}
async function reconcile(f,rows){return o.reconcileWorkReturns(f.plan,f.plan.plan_sha256,f.protocol,f.protocol.protocol_sha256,rows,true);}
test('strict parser rejects duplicates including escaped keys, unsafe integers and trailing values',()=>{
 for(const bad of ['{"a":1,"a":2}','{"a":1,"\\u0061":2}','{"x":9007199254740992}','{"x":1.0}',
  '{"x":1e0}','{"x":NaN}','{"x":1}{}','{"x":[1,]}','{"x":01}','[true false]','{"x":"\\uZZZZ"}'])
   assert.throws(()=>o.parseStrictJson(bad));
 const v=o.parseStrictJson('{"__proto__":{"x":1},"a":[null,true,-2,"abc"]}');
 assert.equal(Object.getPrototypeOf(v),null);assert.equal(v.__proto__.x,1);assert.deepEqual(v.a,[null,true,-2,'abc']);
});
test('arm work order reveals no truth labels, peer operator or candidate answers',async()=>{
 const f=await fixture();assert.equal(f.order.operator_id,'op2');assert.equal(f.order.arm,'owg');
 assert.equal(JSON.stringify(f.order).includes('Private reference truth'),false);
 assert.equal(JSON.stringify(f.order).includes('op1'),false);
 assert.equal(f.order.truth_inventory_included,false);assert.equal(f.order.execution_authorized,false);
 await o.inspectOrder(f.order,f.order.order_sha256);
});
test('missing arm remains missing when reconciling one returned observation',async()=>{
 const f=await fixture(),b=await bundle(f),r=await reconcile(f,[b]);
 assert.equal(r.discovery.observations.length,1);assert.equal(r.all_arms_returned,false);
 assert.deepEqual(r.missing_cells,[{unit_id:'u1',arm:'native'}]);
 assert.equal(r.discovery.observations[0].candidates[0].candidate_id,'c1');
});
test('scope checks and frozen work order lineage are mandatory',async()=>{
 const f=await fixture();f.ret.scope_artifacts_matched_declared.task_sha256=false;
 await assert.rejects(()=>bundle(f));f.ret.scope_artifacts_matched_declared.task_sha256=true;
 const b=await bundle(f);await assert.rejects(()=>reconcile(f,[b,b]));
 b.work_order.operator_id='foreign';await assert.rejects(()=>reconcile(f,[b]));
});
test('explicit failed return never gains a model output or candidates',async()=>{
 const f=await fixture();f.ret={status:'failed'};
 const r=await reconcile(f,[await bundle(f)]);
 assert.deepEqual(r.discovery.observations,[{unit_id:'u1',arm:'owg',status:'failed'}]);
});
test('blind reviewer can grade using only packet, never the private key',async()=>{
 const f=await fixture(),r=await reconcile(f,[await bundle(f)]),discovery=r.discovery;
 let i=0;const {packet,key}=await s.makeBlindPacket(f.plan,f.plan.plan_sha256,discovery,discovery.discovery_sha256,true,()=> 'blind_'+(++i),x=>x);
 const row=await o.makeGrade(packet,packet.packet_sha256,packet.items[0].blind_id,'reviewer','matched','t1',p(15));
 const returned=await o.makeGradeReturn(packet,packet.packet_sha256,'reviewer',[row],true);
 assert.equal(returned.grades[0].truth_id,'t1');assert.equal(JSON.stringify(returned).includes('owg'),false);
 const out=await o.reconcileGradeReturn(f.plan,f.plan.plan_sha256,discovery,discovery.discovery_sha256,packet,packet.packet_sha256,key,key.key_sha256,returned,returned.grades_sha256);
 assert.equal(out.report.arms.owg.recall.lower.numerator,1);
});
test('incomplete grade return preserves unresolved candidates',async()=>{
 const f=await fixture(),r=await reconcile(f,[await bundle(f)]),discovery=r.discovery;
 const {packet}=await s.makeBlindPacket(f.plan,f.plan.plan_sha256,discovery,discovery.discovery_sha256,true);
 const returned=await o.makeGradeReturn(packet,packet.packet_sha256,'reviewer',[],true);
 assert.equal(returned.grades.length,1);assert.equal(returned.grades[0].disposition,'unresolved');
 await assert.rejects(()=>o.makeGrade(packet,packet.packet_sha256,packet.items[0].blind_id,'reviewer','matched','foreign',p(15)));
});
test('exact file digest is raw bytes rather than parsed JSON',async()=>{
 const enc=new TextEncoder(),raw=enc.encode('abc');
 const file={size:raw.byteLength,arrayBuffer:async()=>raw.buffer};
 assert.equal(await o.fileDigest(file),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
 const f=await fixture(),check=await o.compareOrderArtifact(f.order,f.order.order_sha256,'task_sha256',file);
 assert.equal(check.matches,false);await assert.rejects(()=>o.fileDigest({...file,size:10}));
});

test('native orders omit OWG treatment and augmented returns require the exact treatment declaration',async()=>{
 const f=await fixture();
 const native=await o.makeWorkOrder(f.plan,f.plan.plan_sha256,f.protocol,f.protocol.protocol_sha256,'u1','native',true);
 assert.equal(native.owg_evidence_artifact_sha256,null);
 assert.equal(o.assignedArtifactFields(native).includes('owg_evidence_artifact_sha256'),false);
 assert.equal(f.order.owg_evidence_artifact_sha256,f.plan.units[0].owg_evidence_artifact_sha256);
 f.ret.scope_artifacts_matched_declared.owg_evidence_artifact_sha256=false;
 await assert.rejects(()=>bundle(f));
 f.ret.scope_artifacts_matched_declared.owg_evidence_artifact_sha256=true;
 f.ret.assigned_context_only_declared=false;await assert.rejects(()=>bundle(f));
 f.ret.assigned_context_only_declared=true;
 const r=await reconcile(f,[await bundle(f)]);
 assert.equal(r.discovery.observations[0].owg_evidence_artifact_sha256,f.order.owg_evidence_artifact_sha256);
});
