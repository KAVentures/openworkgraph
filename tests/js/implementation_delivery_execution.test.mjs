import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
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
async function freeze(f){return d.freezeLedger(f.basis,f.review.review_sha256,f.protocol,f.protocol.protocol_sha256,f.ledger,true);}
async function report(f){const l=await freeze(f);return d.reportDelivery(f.basis,f.review.review_sha256,f.protocol,f.protocol.protocol_sha256,l,l.ledger_sha256,true);}
test('paired end-to-end labor and first independently reviewed usable skill time',async()=>{
 const f=await fixture(),r=await report(f);
 assert.equal(r.arms.native.human_minutes,40);assert.equal(r.arms.owg.human_minutes,20);
 assert.equal(r.arms.owg.usable_skill.lower.numerator,1);assert.equal(r.arms.owg.usable_skill.lower.denominator,2);
 assert.equal(r.paired_owg_minus_native.first_usable_review_elapsed_minutes.full_pair_delta_mean.numerator,-10);
 assert.equal(r.declared_relative_human_minute_saving.numerator,20);
 assert.equal(r.arms.owg.cost_per_usable_skill_minor.numerator,100);
 assert.equal(r.decision,'declared_criteria_met_review_required');assert.equal(r.deployment_authorized,false);
});
test('missed discovery remains in end-to-end denominator',async()=>{
 const f=await fixture(),r=await report(f),m=r.opportunities.find(x=>x.truth_id==='t2'&&x.arm==='owg');
 assert.equal(m.discovery_status,'missed');assert.equal(m.usable_skill_ever_declared,false);
});
test('failed quality or missing source check cannot count as usable',async()=>{
 const f=await fixture();f.ledger.delivery.find(x=>x.arm==='owg'&&x.truth_id==='t1').attempts[0].source_outcome_met=false;
 const r=await report(f);assert.equal(r.arms.owg.usable_skill.lower.numerator,0);
 assert.equal(r.gates.usable_skill,'not_met');assert.equal(r.arms.owg.cost_per_usable_skill_minor,null);
});
test('later failed revision retains prior first success and does not certify latest',async()=>{
 const f=await fixture(),x=f.ledger.delivery.find(x=>x.arm==='owg'&&x.truth_id==='t1');
 x.status='failed';x.attempts.push({attempt_id:'retry',started_minute:140,finished_minute:150,status:'failed',skill_sha256:null});
 const r=await report(f),row=r.opportunities.find(x=>x.arm==='owg'&&x.truth_id==='t1');
 assert.equal(row.usable_skill_ever_declared,true);assert.equal(row.latest_attempt_qualified,null);
 assert.equal(row.consequential_wrong_action_ever_declared,null);assert.equal(r.gates.paired_wrong_action_increase,'unresolved');
});
test('missing labor and shared spend coverage blocks full-population metrics',async()=>{
 const f=await fixture(),c=f.ledger.coverage.find(x=>x.arm==='owg');c.labor_complete_declared=false;c.labor_inventory_sha256=null;
 f.ledger.shared_coverage.owg={complete_declared:false,inventory_sha256:null};
 const r=await report(f);assert.equal(r.arms.owg.known_human_minutes,20);assert.equal(r.arms.owg.human_minutes,null);
 assert.equal(r.arms.owg.nonlabor_minor,null);assert.equal(r.gates.labor_saving,'unresolved');
});
test('overlapping labor across arms rejected, shared cost counted once',async()=>{
 const f=await fixture();f.ledger.labor[1].actor_id='op1';await assert.rejects(()=>freeze(f));
 f.ledger.labor[1].actor_id='op2';f.ledger.shared_nonlabor.push({receipt_id:'fixed',arm:'owg',category:'platform',currency:'SEK',minor_units:50,basis:'allocated',source_sha256:p(1)});
 const r=await report(f);assert.equal(r.arms.owg.nonlabor_minor,150);
 f.ledger.shared_nonlabor[0].receipt_id='cost_owg';await assert.rejects(()=>freeze(f));
});
test('candidate, output, exact review and source lineage cannot be substituted',async()=>{
 for(const bad of ['candidate','output','source','reviewer','rubric','invocation','timestamp']){
   const f=await fixture(),x=f.ledger.delivery.find(x=>x.arm==='owg'&&x.truth_id==='t1'),a=x.attempts[0];
   if(bad==='candidate')x.candidate_id='foreign';if(bad==='output')x.candidate_output_sha256=p(9);
   if(bad==='source')a.source_state_sha256=p(9);if(bad==='reviewer')a.reviewer_id='op2';if(bad==='rubric')a.acceptance_rubric_sha256=p(8);
   if(bad==='invocation')a.invocation_sha256=p(4);if(bad==='timestamp')a.reviewed_minute=119;
   await assert.rejects(()=>freeze(f));
 }
});
test('protocol requires equal observation duration and exact retained pin',async()=>{
 const f=await fixture();f.spec.windows[1].end_minute+=1;
 await assert.rejects(()=>d.freezeProtocol(f.basis.plan,f.basis.planPin,f.spec,true));
 f.protocol.thresholds.minimum_owg_recall_bps=1;await assert.rejects(()=>freeze(f));
});
test('review cannot bypass original candidate review after changing grade',async()=>{
 const f=await fixture();f.basis.grades[0].truth_id='t2';await assert.rejects(()=>freeze(f));
});
test('explicit unresolved dispositions do not become zero labor or success',async()=>{
 const f=await fixture();const x=f.ledger.delivery.find(x=>x.arm==='owg'&&x.truth_id==='t1');
 delete x.candidate_id;delete x.candidate_output_sha256;delete x.attempts;x.status='withdrawn';
 const r=await report(f);assert.equal(r.arms.owg.usable_skill.lower.numerator,0);assert.equal(r.arms.owg.usable_skill.upper.numerator,1);
 assert.equal(r.arms.owg.cost_per_usable_skill_minor,null);assert.equal(r.arms.owg.first_usable_time_unresolved_count,1);
});

test('open observation window with pending delivery cannot be treated as final failure',async()=>{
 const f=await fixture(),c=f.ledger.coverage.find(x=>x.arm==='owg');Object.assign(c,{window_closed_declared:false,
 attempt_inventory_complete_declared:false,attempt_inventory_sha256:null,labor_complete_declared:false,labor_inventory_sha256:null,
 nonlabor_complete_declared:false,nonlabor_inventory_sha256:null});
 const r=await report(f);assert.equal(r.gates.delivery_inventory_coverage,'unresolved');
 assert.equal(r.arms.owg.usable_skill.upper.numerator,2);
 assert.equal(r.arms.owg.first_usable_time_unresolved_count,1);
});
test('prior unreviewed attempt remains unresolved despite later failure',async()=>{
 const f=await fixture(),x=f.ledger.delivery.find(x=>x.arm==='owg'&&x.truth_id==='t1');
 x.status='failed';x.attempts=[{attempt_id:'pending',started_minute:110,finished_minute:120,status:'review_pending',skill_sha256:p(1)},
 {attempt_id:'retry',started_minute:140,finished_minute:150,status:'failed',skill_sha256:null}];
 const r=await report(f);assert.equal(r.arms.owg.usable_skill.upper.numerator,1);
 assert.equal(r.arms.owg.usable_skill.lower.numerator,0);
});
