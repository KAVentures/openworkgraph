import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as o from '../../dashboard/implementation_delivery_operator.js';
import * as c from '../../dashboard/implementation_delivery_session.js';
const p=n=>n.toString(16).repeat(64);
async function fixture(){
 const plan=await s.freezeStudy({study_id:'pilot',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[
 {unit_id:'u1',team_id:'team',workflow_family:'invoice',source_state_sha256:p(1),documentation_sha256:p(2),
 connector_scope_sha256:p(3),task_sha256:p(4),model_id:'model',model_settings_sha256:p(5),review_rubric_sha256:p(6),
 consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),operators:{native:'op1',owg:'op2'},truth:[
 {truth_id:'t1',importance:'critical',evidence_sha256:p(8),description:'Private reference truth'}]}]},true);
 const spec=d.protocolTemplate(plan,100,100);Object.assign(spec,{acceptance_rubric_sha256:p(9),labor_policy_sha256:p(10),cost_policy_sha256:p(11)});
 const protocol=await d.freezeProtocol(plan,plan.plan_sha256,spec,true);
 let state=await c.begin(plan,plan.plan_sha256);
 state=await c.setProtocol(state,protocol,protocol.protocol_sha256);
 const order=await o.makeWorkOrder(plan,plan.plan_sha256,protocol,protocol.protocol_sha256,'u1','owg',true);
 const ret=o.workReturnTemplate(order);ret.request_sha256=p(12);ret.output_sha256=p(13);
 ret.assigned_context_only_declared=true;
 ret.scope_artifacts_matched_declared=Object.fromEntries(Object.keys(ret.scope_artifacts_matched_declared).map(k=>[k,true]));
 ret.candidates=[{candidate_id:'c1',description:'Proposed candidate',output_sha256:p(14)}];
 const returned=await o.makeWorkReturn(order,order.order_sha256,ret,true);
 const bundle={work_order:order,order_sha256:order.order_sha256,work_return:returned,return_sha256:returned.return_sha256};
 state=await c.setReturn(state,bundle,bundle.return_sha256);
 return {state,bundle,order,ret,plan,protocol};
}
async function graded(f){
 let state=await c.generateBlind(f.state,true);
 const packet=state.blind_packet;
 const grade=await o.makeGrade(packet,packet.packet_sha256,packet.items[0].blind_id,'reviewer','matched','t1',p(15));
 const returned=await o.makeGradeReturn(packet,packet.packet_sha256,'reviewer',[grade],true);
 state=await c.setGrades(state,returned,returned.grades_sha256);
 return state;
}
test('private checkpoint roundtrip recomputes full original discovery chain',async()=>{
 const f=await fixture();let state=await graded(f);
 const derived=await c.derive(state);
 assert.equal(derived.stage,'delivery');assert.equal(derived.discovery_review.arms.owg.recall.lower.numerator,1);
 state=await c.freezeLedgerSpec(state,d.ledgerTemplate(f.plan,derived.discovery_review));
 const ck=await c.checkpoint(state,true),restored=await c.restore(ck,ck.checkpoint_sha256,true);
 assert.equal(restored.derived.stage,'report');assert.equal(restored.derived.delivery_report.deployment_authorized,false);
 assert.equal(restored.approval_restored,false);assert.equal(ck.contains_private_blind_mapping,true);
 assert.equal(restored.derived.return_coverage.all_arms_returned,false);
});
test('changing arm population explicitly invalidates blind packet, grades and ledger',async()=>{
 const f=await fixture(),state=await graded(f);
 const ret=await o.makeWorkReturn(f.order,f.order.order_sha256,{status:'failed'},true);
 const bundle={...f.bundle,work_return:ret,return_sha256:ret.return_sha256};
 await assert.rejects(()=>c.setReturn(state,bundle,bundle.return_sha256,{replace:true}));
 await assert.rejects(()=>c.setReturn(state,bundle,bundle.return_sha256,{clearReview:true}));
 const next=await c.setReturn(state,bundle,bundle.return_sha256,{replace:true,clearReview:true});
 assert.equal(next.blind_packet,null);assert.equal(next.private_key,null);assert.equal(next.grade_return,null);
 assert.equal((await c.derive(next)).discovery.observations[0].status,'failed');
 assert.equal(state.grade_return!==null,true);
});
test('removing a return cannot silently preserve stale blinded review',async()=>{
 const f=await fixture(),state=await graded(f);
 await assert.rejects(()=>c.removeReturn(state,'u1','owg'));
 const next=await c.removeReturn(state,'u1','owg',true);
 assert.equal(next.returns.length,0);assert.equal(next.blind_packet,null);
 assert.equal((await c.derive(next)).missing_cells.length,2);
});
test('independent pin required and downstream without original evidence refused',async()=>{
 const f=await fixture();
 await assert.rejects(()=>c.setReturn(f.state,f.bundle,p(1)));
 const state=await graded(f);state.private_key=null;state.private_key_pin=null;
 await assert.rejects(()=>c.derive(state));
});
test('protocol replacement invalidates every downstream artifact only with explicit confirmation',async()=>{
 const f=await fixture(),state=await graded(f),p0=f.protocol;
 const spec=Object.fromEntries(['acceptance_rubric_sha256','labor_policy_sha256','cost_policy_sha256','windows','thresholds'].map(k=>[k,p0[k]]));
 spec.thresholds={...spec.thresholds,minimum_owg_recall_bps:5000};
 const protocol=await d.freezeProtocol(f.plan,f.plan.plan_sha256,spec,true);
 await assert.rejects(()=>c.setProtocol(state,protocol,protocol.protocol_sha256));
 const next=await c.setProtocol(state,protocol,protocol.protocol_sha256,true);
 assert.equal(next.returns.length,0);assert.equal(next.grade_return,null);assert.equal(next.ledger,null);
 assert.equal((await c.derive(next)).stage,'discovery');
});
test('checkpoint pin and authority flags must remain exact',async()=>{
 const f=await fixture(),ck=await c.checkpoint(f.state,true);
 await assert.rejects(()=>c.restore(ck,p(1),true));await assert.rejects(()=>c.restore(ck,ck.checkpoint_sha256,false));
 ck.approval_restored=true;
 await assert.rejects(()=>c.restore(ck,ck.checkpoint_sha256,true));
});
