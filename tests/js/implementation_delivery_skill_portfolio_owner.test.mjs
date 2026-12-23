import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as O from '../../dashboard/implementation_delivery_skill_portfolio_owner.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function ownerCases({S,D,P,O,assert,portfolioFixtures}){
  const {p,state,repin,scope,project,empty,append,report,row}=portfolioFixtures({S,D,P});
  async function setup(){
    const s=await scope(),a=await project(s,{assigned:true,statuses:{'draft-invoice':state[0]}}),
      b=await project(s,{projectId:'project_b',names:['customer-followup'],assigned:false,statuses:{'customer-followup':state[3]}});
    let l=await append(s,await empty(s),a);l=await append(s,l,b);
    const r=await report(s,l,130),o=await O.makeOwnerLedger(s,s.scope_sha256,l,l.ledger_sha256,[],true);
    return {s,l,r,o,a,b};
  }
  async function packet(g,names=['draft-invoice','review-invoice'],changes={}){
    const selected_assignments=await Promise.all(g.r.rows.filter(r=>r.project_id==='project_a'&&names.includes(r.skill_name))
      .map(async r=>({project_id:r.project_id,skill_name:r.skill_name,action_sha256:await O.actionIdentity(g.s.scope_sha256,r)})));
    return O.makeOwnerPacket(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.r,g.r.report_sha256,
      {owner_id:'owner_a',coordinator_id:'coordinator',review_record_sha256:p('1'),declared_issued_minute:131,selected_assignments,...changes},true);
  }
  function status(a,changes={}){
    return {action_sha256:a.action_sha256,status:'in_progress',declared_status_minute:132,status_review_sha256:p('2'),
      blocker_code:null,evidence_sha256s:[],next_review_due_minute:null,...changes};
  }
  async function returned(v,rows=v.rows.map(a=>status(a)),changes={}){
    return O.makeOwnerReturn(v,v.packet_sha256,{owner_id:v.owner_id,review_record_sha256:p('3'),declared_return_minute:133,statuses:rows,...changes},true);
  }
  function ownerEvent(o,v,r,received=134){
    return {packet:v,packet_sha256:v.packet_sha256,returned:r,return_sha256:r.return_sha256,declared_received_minute:received,
      supersedes:O.currentOwnerSupersession(o,r)};
  }
  async function retain(g,o,v,r,received=134){
    return O.appendOwnerReturn(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,o,o.ledger_sha256,ownerEvent(o,v,r,received),true);
  }
  async function follow(g,o,at=140){
    const r=await report(g.s,g.l,at);
    return O.makeOwnerFollowup(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,r,r.report_sha256,o,o.ledger_sha256,true);
  }
  return [
    ['purpose-limited packet includes only selected exact owner actions',async()=>{
      const g=await setup(),v=await packet(g,['draft-invoice']);
      assert.equal(v.action_count,1);assert.equal(v.owner_id,'owner_a');assert.equal(v.rows[0].skill_name,'draft-invoice');
      assert.equal(v.rows[0].action,'investigate');assert.equal(v.rows[0].historical_risk_return_count,1);
      assert.equal(v.production_approval_granted,false);assert.equal(v.original_project_evidence_included,false);
      assert(!S.canonical(v).includes('customer-followup'));assert(!S.canonical(v).includes('review-invoice'));
      await O.inspectOwnerPacket(v,v.packet_sha256);await O.verifyOwnerPacket(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,v,v.packet_sha256);
    }],
    ['wrong owner, stale action and invalid issue chronology refused',async()=>{
      const g=await setup(),v=await packet(g,['draft-invoice']);
      for(const changes of [{owner_id:'other_owner'},{declared_issued_minute:129},
        {selected_assignments:[{project_id:'project_a',skill_name:'draft-invoice',action_sha256:p('0')}]},
        {selected_assignments:[{project_id:'project_b',skill_name:'customer-followup',action_sha256:p('0')}]}]){
        await assert.rejects(()=>packet(g,['draft-invoice'],changes));
      }
      const wrong=await repin(v,'packet_sha256',{portfolio_ledger_sha256:p('0')});
      await assert.rejects(()=>O.verifyOwnerPacket(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,wrong,wrong.packet_sha256));
    }],
    ['rehashed packet cannot alter counts, authority or reason priority',async()=>{
      const g=await setup(),v=await packet(g,['draft-invoice']);
      for(const changes of [{company_approval_granted:true},{implementation_stage:state[3]},{reason_counts:[]},{missing_case_count:2},{action:'prepare_company_review'}]){
        const bad=await repin(v,'packet_sha256',{rows:[{...v.rows[0],...changes}]});
        await assert.rejects(()=>O.inspectOwnerPacket(bad,bad.packet_sha256));
      }
      const fake=await repin(v,'packet_sha256',{execution_authorized:true});await assert.rejects(()=>O.inspectOwnerPacket(fake,fake.packet_sha256));
    }],
    ['partial status return keeps missing packet actions explicit',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v,[status(v.rows[0])]);
      assert.equal(r.returned_action_count,1);assert.equal(r.missing_action_count,1);assert.equal(r.packet_action_count,2);
      assert.equal(r.work_completion_verified,false);assert.equal(r.includes_original_evidence,false);
      await O.inspectOwnerReturn(v,v.packet_sha256,r,r.return_sha256);
    }],
    ['submitted review requires evidence and blocked or declined requires reason',async()=>{
      const g=await setup(),v=await packet(g),a=v.rows[0];
      for(const changes of [{status:'review_submitted'},{status:'blocked'},{status:'declined'},{blocker_code:'awaiting_company_review'},
        {status:'blocked',blocker_code:'unrecognized'},{evidence_sha256s:[p('4'),p('4')]},{evidence_sha256s:[p('5'),p('4')]},
        {next_review_due_minute:131},{declared_status_minute:130},{declared_status_minute:134}]){
        await assert.rejects(()=>returned(v,[status(a,changes)]));
      }
      const r=await returned(v,[status(a,{status:'review_submitted',evidence_sha256s:[p('4')],next_review_due_minute:140})]);
      assert.equal(r.rows[0].status,'review_submitted');assert.equal(r.work_completion_verified,false);
      const b=await returned(v,[status(a,{status:'blocked',blocker_code:'awaiting_company_review'})]);assert.equal(b.rows[0].blocker_code,'awaiting_company_review');
    }],
    ['unknown or duplicate actions and foreign owner declarations refused',async()=>{
      const g=await setup(),v=await packet(g),a=v.rows[0];
      await assert.rejects(()=>returned(v,[status(a),status(a)]));
      await assert.rejects(()=>returned(v,[status(a,{action_sha256:p('0')})]));
      await assert.rejects(()=>returned(v,[status(a)],{owner_id:'other_owner'}));
      await assert.rejects(()=>returned(v,[status(a)],{declared_return_minute:131}));
    }],
    ['owner follow-up does not change underlying implementation stage',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v,[status(v.rows[0],{status:'review_submitted',evidence_sha256s:[p('4')]})]),
        l=await retain(g,g.o,v,r),f=await follow(g,l);
      assert.equal(f.assignment_count,5);assert.equal(f.current_owner_action_count,2);assert.equal(f.current_owner_return_count,1);
      assert.equal(f.owner_status_counts.review_submitted,1);assert.equal(f.owner_status_counts.awaiting_owner_return,1);
      const x=row(f,'project_a','draft-invoice');assert.equal(x.implementation_stage,state[0]);
      assert.equal(x.fresh_project_review_required,true);assert.equal(x.company_approval_granted,false);
      assert.equal(f.work_completion_verified,false);assert.equal(f.implementation_review_changed,false);
      const current=await report(g.s,g.l,140);
      await O.verifyOwnerFollowup(f,f.report_sha256,g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,current,current.report_sha256,l,l.ledger_sha256);
    }],
    ['owner status supersedes only exact action and retains unselected history',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v),l=await retain(g,g.o,v,r);
      const newer=await returned(v,[status(v.rows[0],{status:'blocked',blocker_code:'requires_additional_test',declared_status_minute:135})],{declared_return_minute:136});
      const next=await retain(g,l,v,newer,137),f=await follow(g,next);
      assert.equal(row(f,'project_a','draft-invoice').owner_status,'blocked');
      assert.equal(row(f,'project_a','draft-invoice').retained_status_count,2);
      assert.equal(row(f,'project_a','review-invoice').owner_status,'in_progress');
      assert.equal(row(f,'project_a','review-invoice').retained_status_count,1);
      assert.equal(next.retained_return_count,2);
    }],
    ['stale supersession, duplicate return and backwards status refused',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v),l=await retain(g,g.o,v,r);
      const newer=await returned(v,[status(v.rows[0],{status:'blocked',blocker_code:'awaiting_original_evidence'})],{declared_return_minute:134});
      const e=ownerEvent(l,v,newer,135);
      for(const change of [{supersedes:[]},{supersedes:e.supersedes.map(x=>({...x,prior_return_sha256:null}))},{declared_received_minute:134}]){
        await assert.rejects(()=>O.appendOwnerReturn(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,l,l.ledger_sha256,{...e,...change},true));
      }
      await assert.rejects(()=>retain(g,l,v,r,136));
      const old=await returned(v,[status(v.rows[0],{declared_status_minute:131})],{declared_return_minute:133});
      await assert.rejects(()=>retain(g,l,v,old,136));
    }],
    ['superseding project return makes historical owner status noncurrent',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v),o=await retain(g,g.o,v,r);
      const newProject=await project(g.s,{names:['draft-invoice'],assigned:true,reviewPin:p('f'),minute:135,statuses:{'draft-invoice':state[1]}});
      const l=await append(g.s,g.l,newProject,136),next={...g,l},f=await follow(next,o);
      const current=row(f,'project_a','draft-invoice');
      assert.equal(current.implementation_stage,state[1]);assert.equal(current.owner_status,'awaiting_owner_return');
      assert.equal(current.latest_owner_return_sha256,null);assert.equal(f.stale_historical_action_count,1);
      assert.equal(f.historical_noncurrent_actions[0].last_declared_status,'in_progress');
      assert.equal(row(f,'project_a','review-invoice').owner_status,'in_progress');
      await O.verifyOwnerPacket(g.s,g.s.scope_sha256,l,l.ledger_sha256,v,v.packet_sha256);
    }],
    ['late historical packet return can be retained without changing current action',async()=>{
      const g=await setup(),v=await packet(g,['draft-invoice']),r=await returned(v);
      const newProject=await project(g.s,{names:['draft-invoice'],assigned:true,reviewPin:p('f'),minute:135,statuses:{'draft-invoice':state[1]}});
      const l=await append(g.s,g.l,newProject,136),next={...g,l};
      const o=await retain(next,g.o,v,r,137),f=await follow(next,o);
      assert.equal(f.stale_historical_action_count,1);assert.equal(row(f,'project_a','draft-invoice').owner_status,'awaiting_owner_return');
    }],
    ['report minute must include all received owner returns; pinned ledger cannot be forged',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v),o=await retain(g,g.o,v,r);
      await assert.rejects(()=>follow(g,o,133));
      const forged=await repin(o,'ledger_sha256',{distinct_returned_action_count:0});
      await assert.rejects(()=>O.inspectOwnerLedger(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,forged,forged.ledger_sha256));
      const wrong=await repin(r,'return_sha256',{work_completion_verified:true});
      await assert.rejects(()=>O.inspectOwnerReturn(v,v.packet_sha256,wrong,wrong.return_sha256));
    }],
    ['owner packet from foreign portfolio history cannot be retained',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v),l=await empty(g.s);
      const o=await O.makeOwnerLedger(g.s,g.s.scope_sha256,l,l.ledger_sha256,[],true);
      await assert.rejects(()=>retain({...g,l},o,v,r));
    }],
    ['explicit confirmations required for owner return and history',async()=>{
      const g=await setup(),v=await packet(g),r=await returned(v);
      await assert.rejects(()=>O.makeOwnerReturn(v,v.packet_sha256,{owner_id:v.owner_id,review_record_sha256:p('1'),declared_return_minute:133,statuses:[status(v.rows[0])]},false));
      await assert.rejects(()=>O.makeOwnerLedger(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,[],false));
      await assert.rejects(()=>O.appendOwnerReturn(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.o,g.o.ledger_sha256,ownerEvent(g.o,v,r),false));
    }]
  ];
}
for(const [name,fn] of ownerCases({S,D,P,O,assert,portfolioFixtures}))test(name,fn);
