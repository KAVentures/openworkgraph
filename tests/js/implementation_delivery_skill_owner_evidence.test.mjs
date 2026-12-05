import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as O from '../../dashboard/implementation_delivery_skill_portfolio_owner.js';
import * as E from '../../dashboard/implementation_delivery_skill_owner_evidence.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

const {p,state,repin,scope,project,empty,append,report}=portfolioFixtures({S,D,P});
async function basis(){
  const s=await scope(),pr=await project(s,{assigned:true,statuses:{'draft-invoice':state[0]}});
  const l=await append(s,await empty(s),pr),r=await report(s,l,130);
  const action=r.rows.find(x=>x.skill_name==='draft-invoice'),id=await O.actionIdentity(s.scope_sha256,action);
  const packet=await O.makeOwnerPacket(s,s.scope_sha256,l,l.ledger_sha256,r,r.report_sha256,
    {owner_id:'owner_a',coordinator_id:'coordinator',review_record_sha256:p('1'),declared_issued_minute:131,
      selected_assignments:[{project_id:action.project_id,skill_name:action.skill_name,action_sha256:id}]},true);
  const ret=await O.makeOwnerReturn(packet,packet.packet_sha256,{owner_id:packet.owner_id,review_record_sha256:p('2'),
    declared_return_minute:133,statuses:[{action_sha256:id,status:'review_submitted',declared_status_minute:132,
      status_review_sha256:p('3'),blocker_code:null,evidence_sha256s:[p('4'),p('5')],next_review_due_minute:null}]},true);
  const initial=await O.makeOwnerLedger(s,s.scope_sha256,l,l.ledger_sha256,[],true);
  const o=await O.appendOwnerReturn(s,s.scope_sha256,l,l.ledger_sha256,initial,initial.ledger_sha256,
    {packet,packet_sha256:packet.packet_sha256,returned:ret,return_sha256:ret.return_sha256,declared_received_minute:134,
      supersedes:O.currentOwnerSupersession(initial,ret)},true);
  const current=await report(s,l,140);
  const f=await O.makeOwnerFollowup(s,s.scope_sha256,l,l.ledger_sha256,current,current.report_sha256,o,o.ledger_sha256,true);
  return {scope:s,scopePin:s.scope_sha256,portfolioLedger:l,portfolioLedgerPin:l.ledger_sha256,report:current,reportPin:current.report_sha256,
    ownerLedger:o,ownerLedgerPin:o.ledger_sha256,followup:f,followupPin:f.report_sha256,id};
}
const row=(ref,disposition='not_examined',extra={})=>({reference_sha256:ref,disposition,observed_raw_sha256:null,observed_byte_count:null,
  review_record_sha256:disposition==='not_examined'?null:p('6'),...extra});
const spec=(b,extra={})=>({action_sha256:b.id,reviewer_id:'reviewer_b',review_record_sha256:p('7'),declared_review_minute:141,
  references:[row(p('4')),row(p('5'))],...extra});
const matched=ref=>row(ref,'compared_raw_sha256',{observed_raw_sha256:ref,observed_byte_count:10});
test('exact original owner reference denominator and scope',async()=>{
  const b=await basis(),v=await E.inspectSubmission(b,b.id);
  assert.deepEqual(v.evidence_sha256s,[p('4'),p('5')]);assert.equal(v.owner_id,'owner_a');
  await assert.rejects(()=>E.inspectSubmission(b,p('0')));
});
test('mixed raw match and unavailable retain full denominator and no approval',async()=>{
  const b=await basis(),v=await E.makeIntake(b,spec(b,{references:[matched(p('4')),row(p('5'),'original_unavailable')]}),true);
  assert.equal(v.reference_count,2);assert.equal(v.result_counts.raw_digest_matches,1);
  assert.equal(v.result_counts.original_unavailable,1);assert.equal(v.all_references_raw_digest_match,false);
  assert.equal(v.fresh_separate_project_review_required,true);assert.equal(v.production_approval_granted,false);
  assert.equal(v.source_truth_verified,false);assert.equal(v.original_file_bytes_included,false);
  await E.verifyIntake(v,v.intake_sha256,b);
});
test('all byte matches do not prove truth or work completion',async()=>{
  const b=await basis(),v=await E.makeIntake(b,spec(b,{references:[matched(p('4')),matched(p('5'))]}),true);
  assert.equal(v.all_references_raw_digest_match,true);assert.equal(v.work_completion_verified,false);
  assert.equal(v.implementation_review_changed,false);assert.equal(v.execution_authorized,false);
});
test('different raw digest and canonical or unknown reference are distinct',async()=>{
  const b=await basis(),v=await E.makeIntake(b,spec(b,{references:[row(p('4'),'compared_raw_sha256',{observed_raw_sha256:p('0'),observed_byte_count:1}),
    row(p('5'),'reference_not_raw_sha256')]}),true);
  assert.equal(v.result_counts.raw_digest_differs,1);assert.equal(v.result_counts.reference_not_raw_sha256,1);
});
test('missing duplicate foreign and malformed reference dispositions refused',async()=>{
  const b=await basis();
  for(const refs of [[],[row(p('4'))],[row(p('4')),row(p('4'))],[row(p('4')),row(p('0'))],
    [row(p('4'),'not_examined',{review_record_sha256:p('6')}),row(p('5'))],
    [row(p('4'),'original_unavailable',{observed_raw_sha256:p('4')}),row(p('5'))],
    [row(p('4'),'compared_raw_sha256',{observed_raw_sha256:p('4'),observed_byte_count:0}),row(p('5'))],
    [row(p('4'),'compared_raw_sha256',{observed_raw_sha256:p('4'),observed_byte_count:16777217}),row(p('5'))]]){
    await assert.rejects(()=>E.makeIntake(b,spec(b,{references:refs}),true));
  }
});
test('explicit consent reviewer separation and declared chronology required',async()=>{
  const b=await basis();
  await assert.rejects(()=>E.makeIntake(b,spec(b),false));
  for(const changes of [{reviewer_id:'owner_a'},{declared_review_minute:139},{review_record_sha256:'invalid'}]){
    await assert.rejects(()=>E.makeIntake(b,spec(b,changes),true));
  }
});
test('resealed outcome assertion or counts cannot pass verification',async()=>{
  const b=await basis(),v=await E.makeIntake(b,spec(b),true);
  for(const changes of [{production_approval_granted:true},{reference_count:1},{all_references_raw_digest_match:true},
    {owner_return_sha256:p('0')},{rows:v.rows.map(x=>({...x,result:'raw_digest_matches'}))}]){
    const bad=await repin(v,'intake_sha256',changes);await assert.rejects(()=>E.verifyIntake(bad,bad.intake_sha256,b));
  }
});
test('superseding exact project review makes previous owner evidence noncurrent',async()=>{
  const b=await basis(),v=await E.makeIntake(b,spec(b),true);
  const pr=await project(b.scope,{names:['draft-invoice'],assigned:true,reviewPin:p('f'),minute:145,statuses:{'draft-invoice':state[1]}});
  const l=await append(b.scope,b.portfolioLedger,pr,146),r=await report(b.scope,l,150);
  const f=await O.makeOwnerFollowup(b.scope,b.scopePin,l,l.ledger_sha256,r,r.report_sha256,b.ownerLedger,b.ownerLedgerPin,true);
  const newer={...b,portfolioLedger:l,portfolioLedgerPin:l.ledger_sha256,report:r,reportPin:r.report_sha256,followup:f,followupPin:f.report_sha256};
  await assert.rejects(()=>E.verifyIntake(v,v.intake_sha256,newer));
  await assert.rejects(()=>E.inspectSubmission(newer,b.id));
});
test('exact byte hashing and invalid file size',async()=>{
  const file=new Blob(['abc']),v=await E.compareLocalFile(file);
  assert.equal(v.observed_raw_sha256,'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');assert.equal(v.observed_byte_count,3);
  await assert.rejects(()=>E.compareLocalFile(new Blob([])));
  await assert.rejects(()=>E.compareLocalFile({size:16777217,arrayBuffer:async()=>new ArrayBuffer(1)}));
  await assert.rejects(()=>E.compareLocalFile({size:2,arrayBuffer:async()=>new ArrayBuffer(1)}));
});
