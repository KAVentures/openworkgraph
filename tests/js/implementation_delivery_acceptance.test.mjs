import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as a from '../../dashboard/implementation_delivery_acceptance.js';
const p=n=>(n.toString(16)).repeat(64);
async function fixture(){
 const u={unit_id:'u1',team_id:'team',workflow_family:'invoice',source_state_sha256:p(1),
 documentation_sha256:p(2),connector_scope_sha256:p(3),task_sha256:p(4),model_id:'model',model_settings_sha256:p(5),
 review_rubric_sha256:p(6),consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),operators:{native:'op1',owg:'op2'},
 truth:[{truth_id:'t1',importance:'critical',evidence_sha256:p(8),description:'Reference A'},
 {truth_id:'t2',importance:'standard',evidence_sha256:p(9),description:'Reference B'}]};
 const plan=await s.freezeStudy({study_id:'pilot',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[u]},true);
 const obs=s.ARMS.map(arm=>({unit_id:'u1',arm,status:'completed',...Object.fromEntries([
 'source_state_sha256','documentation_sha256','connector_scope_sha256','task_sha256','model_id','model_settings_sha256'].map(k=>[k,u[k]])),
 operator_id:u.operators[arm],owg_evidence_artifact_sha256:arm==='owg'?u.owg_evidence_artifact_sha256:null,assigned_context_only_declared:true,request_sha256:p(3),output_sha256:p(4),
 candidates:[{candidate_id:'c1',description:'Candidate',output_sha256:p(5)}]}));
 const discovery=await s.freezeDiscovery(plan,plan.plan_sha256,obs);
 let n=0;const {packet,key}=await s.makeBlindPacket(plan,plan.plan_sha256,discovery,discovery.discovery_sha256,true,()=> 'blind_'+(++n),a=>a);
 const grades=key.mapping.map(m=>({blind_id:m.blind_id,disposition:'matched',truth_id:'t1',reviewer_id:'reviewer',
 review_rubric_sha256:p(6),item_sha256:m.item_sha256,review_evidence_sha256:p(8)}));
 const basis={plan,planPin:plan.plan_sha256,discovery,discoveryPin:discovery.discovery_sha256,packet,packetPin:packet.packet_sha256,
 key,keyPin:key.key_sha256,reviewerId:'reviewer',grades};
 const review=await s.reviewDiscovery(plan,plan.plan_sha256,discovery,discovery.discovery_sha256,packet,packet.packet_sha256,
 key,key.key_sha256,'reviewer',grades,true);
 const spec=d.protocolTemplate(plan,100,100);Object.assign(spec,{acceptance_rubric_sha256:p(9),labor_policy_sha256:p(10),cost_policy_sha256:p(11)});
 spec.thresholds.minimum_owg_recall_bps=5000;spec.thresholds.minimum_owg_usable_skill_bps=5000;spec.thresholds.maximum_owg_nonlabor_per_usable_skill_minor=1000;
 const protocol=await d.freezeProtocol(plan,plan.plan_sha256,spec,true);
 const ledger=d.ledgerTemplate(plan,review);
 const attempt=(arm,opts={})=>({attempt_id:'try_'+arm,started_minute:110,finished_minute:120,status:'reviewed',skill_sha256:p(1),
 reviewed_spec_sha256:p(2),client_setup_sha256:p(3),invocation_sha256:arm==='native'?p(4):p(5),output_sha256:p(6),
 source_check_sha256:p(7),review_evidence_sha256:p(8),reviewed_minute:arm==='native'?140:130,reviewer_id:'reviewer2',
 acceptance_rubric_sha256:p(9),source_state_sha256:p(1),mode:'shadow',task_success:true,consequential_wrong_action:false,
 exception_handling_adequate:true,authorization_requirements_reviewed:true,rollback_reviewed:true,source_outcome_met:true,...opts});
 for(const arm of s.ARMS){
   const row=ledger.delivery.find(r=>r.arm===arm&&r.truth_id==='t1');
   Object.assign(row,{status:'reviewed',candidate_id:'c1',candidate_output_sha256:p(5),attempts:[attempt(arm)]});
   const cov=ledger.coverage.find(r=>r.arm===arm);Object.assign(cov,{window_closed_declared:true,attempt_inventory_complete_declared:true,attempt_inventory_sha256:p(12),labor_complete_declared:true,nonlabor_complete_declared:true,
     labor_inventory_sha256:p(12),nonlabor_inventory_sha256:p(13)});
   ledger.shared_coverage[arm]={complete_declared:true,inventory_sha256:p(14)};
   ledger.labor.push({interval_id:'interval_'+arm,unit_id:'u1',arm,actor_id:arm==='native'?'op1':'op2',truth_id:'t1',
     phase:'skill_authoring',start_minute:100,end_minute:arm==='native'?140:120,evidence_sha256:p(15)});
   ledger.nonlabor.push({receipt_id:'cost_'+arm,unit_id:'u1',arm,truth_id:'t1',category:'model',currency:'SEK',
     minor_units:arm==='native'?200:100,basis:'estimated',source_sha256:null,recorded_minute:125});
 }
 return {basis,review,protocol,ledger,attempt,spec};
}

async function pending(){
 const f=await fixture();
 const selected=[];
 for(const row of f.ledger.delivery.filter(r=>r.status==='reviewed')){
   const old=row.attempts[0];
   selected.push(Object.fromEntries(['attempt_id','reviewed_spec_sha256','client_setup_sha256','invocation_sha256','output_sha256','source_check_sha256'].map(k=>[k,old[k]])));
   row.attempts[0]={attempt_id:old.attempt_id,started_minute:old.started_minute,finished_minute:old.finished_minute,
     status:'review_pending',skill_sha256:old.skill_sha256};
   row.status='review_pending';
 }
 return {...f,selected};
}
async function packet(f){
 let n=0;return a.makePacket(f.basis,f.review.review_sha256,f.protocol,f.protocol.protocol_sha256,
 f.ledger,f.selected,true,()=> 'blind_'+(++n),items=>items.slice().reverse());
}
function grades(p){
 return p.items.map(i=>({blind_id:i.blind_id,disposition:'reviewed',reviewed_minute:130,
   review_evidence_sha256:p0(),artifact_matches_declared:Object.fromEntries(a.ARTIFACTS.map(k=>[k,true])),
   ...Object.fromEntries(a.FLAGS.map(k=>[k,k!=='consequential_wrong_action']))}));
}
function p0(){return p(8);}
async function returned(p,reviewer='independent_delivery_reviewer',rows=grades(p)){
 return a.makeReturn(p,p.packet_sha256,reviewer,rows,true);
}
async function apply(f,pack,key,r){
 return a.applyReturn(f.basis,f.review.review_sha256,f.protocol,f.protocol.protocol_sha256,f.ledger,
 pack,pack.packet_sha256,key,key.key_sha256,r,r.return_sha256,true);
}
test('blind delivery packet removes arm, operator, candidate and attempt identity',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f);
 assert.equal(pack.items.length,2);assert.equal(key.mapping.length,2);
 for(const item of pack.items){assert.equal(item.arm,undefined);assert.equal(item.attempt_id,undefined);assert.equal(item.unit_id,undefined);
 assert.equal(item.candidate_id,undefined);assert.equal(item.artifact_pins.acceptance_rubric_sha256,f.protocol.acceptance_rubric_sha256);}
 assert.equal(pack.private_mapping_included,false);
});
test('independent grade receipt applied only to exact pending attempts',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f),r=await returned(pack),result=await apply(f,pack,key,r);
 assert.equal(result.applied_attempt_ids.length,2);assert.equal(result.unresolved_attempt_ids.length,0);
 assert.equal(result.execution_authorized,false);
 assert.equal(f.ledger.delivery.find(r=>r.arm==='owg'&&r.truth_id==='t1').status,'review_pending');
 const updated=result.ledger_spec.delivery.find(r=>r.arm==='owg'&&r.truth_id==='t1');
 assert.equal(updated.status,'reviewed');assert.equal(updated.attempts[0].reviewer_id,'independent_delivery_reviewer');
 assert.equal(updated.attempts[0].source_check_sha256,f.selected.find(r=>r.attempt_id==='try_owg').source_check_sha256);
});
test('unresolved item stays in pending state and no grade fabricated',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f),rows=grades(pack);
 rows[0]={blind_id:rows[0].blind_id,disposition:'unresolved'};
 const result=await apply(f,pack,key,await returned(pack,'reviewer3',rows));
 assert.equal(result.applied_attempt_ids.length,1);assert.equal(result.unresolved_attempt_ids.length,1);
});
test('all artifact checks and explicit complete blind population required',async()=>{
 const f=await pending(),{packet:pack}=await packet(f),rows=grades(pack);
 rows[0].artifact_matches_declared.source_check_sha256=false;
 await assert.rejects(()=>returned(pack,'reviewer3',rows));
 await assert.rejects(()=>returned(pack,'reviewer3',grades(pack).slice(1)));
});
test('operator cannot grade own study, changed pending attempt cannot be substituted',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f);
 await assert.rejects(async()=>apply(f,pack,key,await returned(pack,'op2')));
 const r=await returned(pack);f.ledger.delivery.find(r=>r.arm==='owg'&&r.truth_id==='t1').attempts[0].skill_sha256=p(9);
 await assert.rejects(()=>apply(f,pack,key,r));
});
test('reused invocation or duplicate selection rejected before exporting',async()=>{
 const f=await pending();f.selected[0].invocation_sha256=f.selected[1].invocation_sha256;await assert.rejects(()=>packet(f));
 f.selected[0].invocation_sha256=p(4);f.selected.push(f.selected[0]);await assert.rejects(()=>packet(f));
});
test('wrong retained mapping pin or invalid reviewed time cannot apply',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f),r=await returned(pack);
 await assert.rejects(()=>a.applyReturn(f.basis,f.review.review_sha256,f.protocol,f.protocol.protocol_sha256,
 f.ledger,pack,pack.packet_sha256,key,p(0),r,r.return_sha256,true));
 const rows=grades(pack);rows[0].reviewed_minute=119;
 await assert.rejects(async()=>apply(f,pack,key,await returned(pack,'reviewer3',rows)));
});
test('exact source failure remains a reviewed nonqualifying attempt',async()=>{
 const f=await pending(),{packet:pack,key}=await packet(f),rows=grades(pack);
 rows[0].source_outcome_met=false;
 const result=await apply(f,pack,key,await returned(pack,'reviewer3',rows));
 const failed=result.ledger_spec.delivery.flatMap(r=>r.attempts||[]).find(x=>x.source_outcome_met===false);
 assert.equal(d.qualifies(failed),false);
});
