import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as s from '../../dashboard/implementation_delivery_study.js';
const p=n=>String(n).repeat(64);
const unit=(id='u1')=>({unit_id:id,team_id:'team',workflow_family:'invoice',source_state_sha256:p(1),
 documentation_sha256:p(2),connector_scope_sha256:p(3),task_sha256:p(4),model_id:'model',
 model_settings_sha256:p(5),review_rubric_sha256:p(6),consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),
 operators:{native:'operator_a',owg:'operator_b'},truth:[
 {truth_id:'t1',importance:'critical',evidence_sha256:p(8),description:'Reference A'},
 {truth_id:'t2',importance:'standard',evidence_sha256:p(9),description:'Reference B'}]});
const spec=()=>({study_id:'pilot',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[unit()]});
const completed=(u,arm,ids)=>({unit_id:u.unit_id,arm,status:'completed',source_state_sha256:u.source_state_sha256,
 documentation_sha256:u.documentation_sha256,connector_scope_sha256:u.connector_scope_sha256,task_sha256:u.task_sha256,
 model_id:u.model_id,model_settings_sha256:u.model_settings_sha256,operator_id:u.operators[arm],
 owg_evidence_artifact_sha256:arm==='owg'?u.owg_evidence_artifact_sha256:null,assigned_context_only_declared:true,
 request_sha256:p(1),output_sha256:p(2),candidates:ids.map(id=>({candidate_id:id,description:'Candidate '+id,output_sha256:p(3)}))});
async function fixture(){
 const plan=await s.freezeStudy(spec(),true);
 const discovery=await s.freezeDiscovery(plan,plan.plan_sha256,[completed(plan.units[0],'native',['a']),
 completed(plan.units[0],'owg',['b','c','d','e'])]);
 let i=0;const {packet,key}=await s.makeBlindPacket(plan,plan.plan_sha256,discovery,discovery.discovery_sha256,true,()=> 'blind_'+(++i),x=>x.reverse());
 const grade=(id,disposition,truth_id)=>{const m=key.mapping.find(r=>r.candidate_id===id);return {blind_id:m.blind_id,disposition,truth_id,
 reviewer_id:'reviewer',review_rubric_sha256:p(6),item_sha256:m.item_sha256,review_evidence_sha256:p(8)};};
 const grades=[grade('a','matched','t1'),grade('b','matched','t1'),grade('c','matched','t1'),grade('d','matched','t2'),grade('e','unsupported',null)];
 return {plan,discovery,packet,key,grades};
}
async function review(f,grades=f.grades,reviewer='reviewer'){return s.reviewDiscovery(f.plan,f.plan.plan_sha256,f.discovery,f.discovery.discovery_sha256,
 f.packet,f.packet.packet_sha256,f.key,f.key.key_sha256,reviewer,grades,true);}
test('paired discovery includes missed truth, duplicate matches and false positives',async()=>{
 const f=await fixture(),r=await review(f);
 assert.equal(r.arms.native.recall.lower.numerator,1);assert.equal(r.arms.native.recall.lower.denominator,2);
 assert.equal(r.arms.owg.recall.lower.numerator,2);
 assert.equal(r.arms.owg.duplicate_matches,1);assert.equal(r.arms.owg.unsupported,1);
 assert.equal(r.arms.owg.unique_precision.lower.numerator,2);assert.equal(r.arms.owg.unique_precision.lower.denominator,4);
 assert.equal(r.paired_owg_minus_native.recall.lower.numerator,1);
 assert.deepEqual(r.rows.find(x=>x.arm==='native').missed_truth_ids,['t2']);
 assert.equal(r.execution_authorized,false);
});
test('unresolved candidate leaves sharp bounded recall, not automatic match',async()=>{
 const f=await fixture(),r=await review(f,f.grades.filter((_,i)=>i!==3));
 const row=r.rows.find(x=>x.arm==='owg');assert.equal(row.recall.lower.numerator,1);assert.equal(row.recall.upper.numerator,2);
 assert.deepEqual(row.possibly_missed_truth_ids,['t2']);assert.equal(r.all_candidates_reviewed,false);
});
test('missing arm remains in truth denominator and precision is unknown',async()=>{
 const plan=await s.freezeStudy(spec(),true);
 const d=await s.freezeDiscovery(plan,plan.plan_sha256,[{unit_id:'u1',arm:'owg',status:'withdrawn'}]);
 const {packet,key}=await s.makeBlindPacket(plan,plan.plan_sha256,d,d.discovery_sha256,true);
 const r=await s.reviewDiscovery(plan,plan.plan_sha256,d,d.discovery_sha256,packet,packet.packet_sha256,key,key.key_sha256,'reviewer',[],true);
 assert.equal(r.arms.owg.recall.lower.numerator,0);assert.equal(r.arms.owg.recall.upper.numerator,2);
 assert.equal(r.arms.owg.unique_precision.lower,null);assert.equal(r.paired_owg_minus_native.recall.lower.numerator,-2);
});
test('completed empty candidate list gives known zero recall, undefined precision',async()=>{
 const plan=await s.freezeStudy(spec(),true),u=plan.units[0];
 const d=await s.freezeDiscovery(plan,plan.plan_sha256,[completed(u,'native',[]),completed(u,'owg',[])]);
 const {packet,key}=await s.makeBlindPacket(plan,plan.plan_sha256,d,d.discovery_sha256,true);
 const r=await s.reviewDiscovery(plan,plan.plan_sha256,d,d.discovery_sha256,packet,packet.packet_sha256,key,key.key_sha256,'reviewer',[],true);
 assert.equal(r.arms.owg.recall.upper.numerator,0);assert.equal(r.arms.owg.unique_precision.lower,null);assert.equal(r.all_candidates_reviewed,true);
});
test('blind packet omits arm and operator and keeps private mapping separately',async()=>{
 const f=await fixture();for(const i of f.packet.items){assert.deepEqual(Object.keys(i).sort(),['blind_id','description','unit_id']);}
 assert.equal(f.packet.arm_labels_removed,true);assert.equal(f.packet.blinding_verified,false);
 assert.equal(f.key.mapping.length,5);assert.equal(f.key.external_sharing_authorized,false);
});
test('recomputed packet/key cannot silently substitute a candidate',async()=>{
 const f=await fixture();f.packet.items[0].description='changed';
 f.packet=await s.seal(s.BLIND,Object.fromEntries(Object.entries(f.packet).filter(([k])=>!['format','packet_sha256'].includes(k))),'packet_sha256');
 f.key=await s.seal(s.KEY,{...Object.fromEntries(Object.entries(f.key).filter(([k])=>!['format','key_sha256'].includes(k))),packet_sha256:f.packet.packet_sha256},'key_sha256');
 await assert.rejects(()=>review(f));
});
test('scope, reviewer and truth checks fail closed',async()=>{
 const f=await fixture();const bad=[{...f.grades[0],truth_id:'unknown'},{...f.grades[0],item_sha256:p(9)},
 {...f.grades[0],review_rubric_sha256:p(9)},{...f.grades[0],reviewer_id:'operator_a'}];
 for(const row of bad)await assert.rejects(()=>review(f,[row],row.reviewer_id));
 await assert.rejects(()=>review(f,[f.grades[0],f.grades[0]]));
 const u=f.plan.units[0];await assert.rejects(()=>s.freezeDiscovery(f.plan,f.plan.plan_sha256,[{...completed(u,'owg',['a']),source_state_sha256:p(9)}]));
});
test('plan refuses shared operator, duplicate unit, unplanned status and fractional numbers',async()=>{
 const a=spec();a.units[0].operators.owg=a.units[0].operators.native;await assert.rejects(()=>s.freezeStudy(a,true));
 const b=spec();b.units.push(unit());await assert.rejects(()=>s.freezeStudy(b,true));
 assert.throws(()=>s.canonical({number:0.1}));assert.throws(()=>s.canonical({number:Infinity}));
 const f=await fixture();await assert.rejects(()=>s.freezeDiscovery(f.plan,f.plan.plan_sha256,[{unit_id:'u1',arm:'owg',status:'reviewed'}]));
});
test('canonical hashing is independent of object key order',async()=>{
 assert.equal(await s.digest({b:2,a:1}),await s.digest({a:1,b:2}));
 assert.equal(await s.digest({a:1}), '015abd7f5cc57a2dd94b7590f04ad8084273905ee33ec5cebeae62276a97f862');
});
test('critical truth denominators do not silently include noncritical references',async()=>{
 const f=await fixture(),r=await review(f);
 assert.equal(r.arms.owg.critical_recall.denominator,1);assert.equal(r.paired_owg_minus_native.critical_recall.upper.numerator,0);
});
