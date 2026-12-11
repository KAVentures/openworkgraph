import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as R from '../../dashboard/implementation_delivery_skill_release_review.js';
import * as T from '../../dashboard/implementation_delivery_skill_target_inspection.js';
import * as F from '../../dashboard/implementation_delivery_skill_target_fleet.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
import {releaseFixtures} from './fixtures/implementation_delivery_skill_release_review.mjs';
import {targetFixtures} from './fixtures/implementation_delivery_skill_target_inspection.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function targetFleetCases({S,D,P,R,T,F,portfolioFixtures,releaseFixtures,targetFixtures,assert}){
  const f=targetFixtures({S,D,P,R,T,portfolioFixtures,releaseFixtures});
  const {p,state,repin,scenario,basis,request,capture,observed,project,append,report,decision,bundle,retain}=f;
  async function setup(options={}){
    const g=await scenario(options),a=await request(g.b),b=await request(g.b,{target_id:'target_b',target_binding_sha256:p('e')});
    return {...g,a,bRequest:b};
  }
  const wrap=r=>({request:r,request_sha256:r.request_sha256});
  function spec(g,changes={}){
    return {coordinator_id:'fleet_coordinator',inventory_review_sha256:p('f'),declared_frozen_minute:140,
      requests:[wrap(g.a),wrap(g.bRequest)],exclusions:[],...changes};
  }
  async function freeze(g,changes={}){return F.makeTargetFleetScope(g.b,spec(g,changes),true);}
  async function empty(g,s){return F.makeTargetFleetHistory(g.b,s,s.fleet_scope_sha256,[],true);}
  async function checkpoint(r,captures){return T.makeTargetCheckpoint(r,r.request_sha256,captures,true);}
  async function add(g,s,h,c,at=143){
    return F.appendTargetFleetReturn(g.b,s,s.fleet_scope_sha256,h,h.fleet_history_sha256,
      {checkpoint:c,checkpoint_sha256:c.checkpoint_sha256,declared_received_minute:at,supersedes_checkpoint_sha256:F.previousCheckpointPin(h,c)},true);
  }
  async function review(g,s,h,at=144){
    const b=await basis(g.g,g.x.h,at);return F.makeTargetFleetReport(b,s,s.fleet_scope_sha256,h,h.fleet_history_sha256,true);
  }
  const target=(r,id)=>r.targets.find(t=>t.target_id===id);
  const assignment=(r,name='draft-invoice')=>r.rows.find(x=>x.project_id==='project_a'&&x.skill_name===name);
  return [
    ['complete original assignment denominator and distinct selected targets',async()=>{
      const g=await setup(),s=await freeze(g);
      assert.equal(s.assignment_count,5);assert.equal(s.current_release_assignment_count,1);
      assert.equal(s.selected_target_assignment_count,2);assert.equal(s.distinct_declared_target_count,2);
      assert.equal(s.assignments_with_selected_targets,1);assert.equal(s.assignments_without_selected_targets,0);
      assert.equal(assignment(s).selected_target_count,2);assert.equal(assignment(s,'review-invoice').selected_target_count,null);
      assert.equal(s.unselected_target_population_unknown,true);assert.equal(s.deployment_verified,false);
      await F.verifyTargetFleetScope(g.b,s,s.fleet_scope_sha256);
    }],
    ['current released assignment must explicitly select targets or be excluded',async()=>{
      const g=await setup(),e={project_id:'project_a',skill_name:'draft-invoice',reason:'target_inventory_not_yet_reviewed',review_record_sha256:p('1')};
      await assert.rejects(()=>freeze(g,{requests:[]}));
      await assert.rejects(()=>freeze(g,{exclusions:[e]}));
      await assert.rejects(()=>freeze(g,{requests:[],exclusions:[{...e,skill_name:'review-invoice'}]}));
      const s=await freeze(g,{requests:[],exclusions:[e]}),h=await empty(g,s),r=await review(g,s,h);
      assert.equal(s.selected_target_assignment_count,0);assert.equal(s.assignments_without_selected_targets,1);
      assert.equal(assignment(r).assignment_target_state,'no_selected_target');
      assert.equal(assignment(r).selected_target_count,null);
    }],
    ['duplicate target labels, binding aliases and request duplicates refused',async()=>{
      const g=await setup();
      const different=await request(g.b,{target_id:'target_a',target_binding_sha256:p('e')});
      const alias=await request(g.b,{target_id:'target_alias',target_binding_sha256:g.a.target_binding_sha256});
      for(const rows of [[wrap(g.a),wrap(g.a)],[wrap(g.a),wrap(different)],[wrap(g.a),wrap(alias)]]){
        await assert.rejects(()=>freeze(g,{requests:rows}));
      }
    }],
    ['target requests reconstruct exact release lineage not just self-resealed pins',async()=>{
      const g=await setup(),v=await repin(g.a,'request_sha256',{desired_skill_sha256:p('0')});
      await T.inspectTargetRequest(v,v.request_sha256);
      await assert.rejects(()=>freeze(g,{requests:[wrap(v)]}));
      const later=await basis(g.g,g.x.h,141),other=await request(later,{declared_issued_minute:141});
      await assert.rejects(()=>freeze(g,{requests:[wrap(other)]}));
      await assert.rejects(()=>freeze(g,{declared_frozen_minute:139}));
      await assert.rejects(()=>freeze(g,{declared_frozen_minute:150}));
    }],
    ['empty history preserves missing targets without claiming no deployment',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s),r=await review(g,s,h);
      assert.equal(r.assignment_count,5);assert.equal(r.returned_target_assignment_count,0);
      assert.equal(r.target_state_counts.awaiting_target_observation,2);
      assert.equal(assignment(r).assignment_target_state,'incomplete_target_observations');
      assert.equal(target(r,'target_a').latest_selected_files_match,null);assert.equal(r.deployment_verified,false);
      assert.equal(r.company_target_population_independently_verified,false);
    }],
    ['one returned target never covers another; both fresh returns reconcile',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await checkpoint(g.a,[await capture(g.a)]),h1=await add(g,s,h,a),r1=await review(g,s,h1);
      assert.equal(r1.target_state_counts.selected_files_match_current_declared_expectation,1);
      assert.equal(r1.target_state_counts.awaiting_target_observation,1);
      assert.equal(assignment(r1).assignment_target_state,'incomplete_target_observations');
      const b=await checkpoint(g.bRequest,[await capture(g.bRequest,{run_id:'2'.repeat(32)})]);
      const h2=await add(g,s,h1,b),r2=await review(g,s,h2);
      assert.equal(r2.returned_target_assignment_count,2);assert.equal(r2.retained_capture_count,2);
      assert.equal(assignment(r2).assignment_target_state,'all_selected_targets_match');
      assert.equal(r2.execution_authorized,false);assert.equal(r2.effective_client_configuration_verified,false);
    }],
    ['drift remains historical after fresh matching capture and other targets preserved',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await capture(g.a,{observations:observed(g.a).map(r=>r.slot==='skill'?{...r,observed_sha256:p('0')}:r)}),
        b=await capture(g.bRequest,{run_id:'2'.repeat(32)});
      let l=await add(g,s,h,await checkpoint(g.a,[a]));l=await add(g,s,l,await checkpoint(g.bRequest,[b]));
      const r=await review(g,s,l);
      assert.equal(assignment(r).assignment_target_state,'selected_file_discrepancy');
      assert.equal(target(r,'target_a').latest_discrepant_slots[0].slot,'skill');
      const after=await capture(g.a,{run_id:'3'.repeat(32),declared_capture_started_minute:143,declared_capture_finished_minute:144});
      const next=await add(g,s,l,await checkpoint(g.a,[a,after]),145),result=await review(g,s,next,145);
      assert.equal(assignment(result).assignment_target_state,'all_selected_targets_match');
      assert.equal(result.historical_discrepancy_capture_count,1);assert.equal(result.retained_capture_count,3);
      assert.equal(target(result,'target_b').capture_count,1);assert.equal(next.retained_return_count,3);
      assert(F.extendsTargetFleetHistory(l,next));assert(!F.extendsTargetFleetHistory(next,l));
    }],
    ['stale observation at age boundary and discrepancy precedence',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await capture(g.a),b=await capture(g.bRequest,{run_id:'2'.repeat(32),skill_directory_state:'unexpected_members'});
      let l=await add(g,s,h,await checkpoint(g.a,[a]));l=await add(g,s,l,await checkpoint(g.bRequest,[b]));
      assert.equal(target(await review(g,s,l,145),'target_a').target_state,'selected_files_match_current_declared_expectation');
      const r=await review(g,s,l,146);
      assert.equal(target(r,'target_a').target_state,'declared_capture_stale');
      assert.equal(target(r,'target_b').target_state,'selected_file_discrepancy');
      assert.equal(assignment(r).assignment_target_state,'selected_file_discrepancy');
    }],
    ['duplicate capture run across unrelated targets, empty and foreign return refused',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await checkpoint(g.a,[await capture(g.a)]),l=await add(g,s,h,a);
      const duplicate=await checkpoint(g.bRequest,[await capture(g.bRequest)]);
      await assert.rejects(()=>add(g,s,l,duplicate));
      const no=await checkpoint(g.bRequest,[]);await assert.rejects(()=>add(g,s,l,no));
      const other=await request(g.b,{target_id:'target_c',target_binding_sha256:p('c')});
      const c=await checkpoint(other,[await capture(other,{run_id:'4'.repeat(32)})]);
      await assert.rejects(()=>add(g,s,l,c));
    }],
    ['updates require exact previous checkpoint prefix and increasing receipt',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s),a=await capture(g.a),old=await checkpoint(g.a,[a]),l=await add(g,s,h,old);
      const b=await capture(g.a,{run_id:'2'.repeat(32),declared_capture_started_minute:143,declared_capture_finished_minute:144});
      const proper=await checkpoint(g.a,[a,b]),rewritten=await checkpoint(g.a,[b]);
      await assert.rejects(()=>add(g,s,l,old,145));
      await assert.rejects(()=>add(g,s,l,rewritten,145));
      await assert.rejects(()=>add(g,s,l,proper,143));
      await assert.rejects(()=>F.appendTargetFleetReturn(g.b,s,s.fleet_scope_sha256,l,l.fleet_history_sha256,
        {checkpoint:proper,checkpoint_sha256:proper.checkpoint_sha256,declared_received_minute:145,supersedes_checkpoint_sha256:null},true));
    }],
    ['current release expiration does not erase latest file discrepancy or past capture',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await capture(g.a,{skill_directory_state:'unexpected_members'}),l=await add(g,s,h,await checkpoint(g.a,[a]));
      const r=await review(g,s,l,150);
      assert.equal(target(r,'target_a').target_state,'release_record_no_longer_current');
      assert.equal(target(r,'target_a').latest_selected_files_match,false);
      assert.equal(target(r,'target_a').historical_discrepancy_capture_count,1);
      assert.equal(assignment(r).assignment_target_state,'release_record_no_longer_current');
    }],
    ['superseded release project evidence keeps historical target scope reconstructable',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      const a=await capture(g.a),l=await add(g,s,h,await checkpoint(g.a,[a]));
      const newer=await project(g.g.s,{names:['draft-invoice'],assigned:true,statuses:{'draft-invoice':state[3]},reviewPin:p('f'),minute:145});
      const portfolio=await append(g.g.s,g.g.l,newer,146),nextG={...g.g,l:portfolio},b=await basis(nextG,g.x.h,147);
      const r=await F.makeTargetFleetReport(b,s,s.fleet_scope_sha256,l,l.fleet_history_sha256,true);
      assert.equal(target(r,'target_a').target_state,'release_record_no_longer_current');assert.equal(r.retained_capture_count,1);
      assert.equal(r.returned_target_assignment_count,1);
    }],
    ['future receipt and forged scope/history/report counts rejected',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s),a=await capture(g.a),l=await add(g,s,h,await checkpoint(g.a,[a]),145);
      await assert.rejects(()=>review(g,s,l,144));
      const b=await basis(g.g,g.x.h,145),r=await review(g,s,l,145);
      await F.verifyTargetFleetReport(b,s,s.fleet_scope_sha256,l,l.fleet_history_sha256,r,r.report_sha256);
      const wrongScope=await repin(s,'fleet_scope_sha256',{assignment_count:4});
      await assert.rejects(()=>F.verifyTargetFleetScope(b,wrongScope,wrongScope.fleet_scope_sha256));
      const wrongHistory=await repin(l,'fleet_history_sha256',{retained_capture_count:0});
      await assert.rejects(()=>F.inspectTargetFleetHistory(b,s,s.fleet_scope_sha256,wrongHistory,wrongHistory.fleet_history_sha256));
      const wrongReport=await repin(r,'report_sha256',{deployment_verified:true});
      await assert.rejects(()=>F.verifyTargetFleetReport(b,s,s.fleet_scope_sha256,l,l.fleet_history_sha256,wrongReport,wrongReport.report_sha256));
    }],
    ['explicit confirmation required for inventory, history and reconciliation',async()=>{
      const g=await setup(),s=await freeze(g),h=await empty(g,s);
      await assert.rejects(()=>F.makeTargetFleetScope(g.b,spec(g),false));
      await assert.rejects(()=>F.makeTargetFleetHistory(g.b,s,s.fleet_scope_sha256,[],false));
      await assert.rejects(()=>F.makeTargetFleetReport(g.b,s,s.fleet_scope_sha256,h,h.fleet_history_sha256,false));
    }]
  ];
}
for(const [name,fn] of targetFleetCases({S,D,P,R,T,F,portfolioFixtures,releaseFixtures,targetFixtures,assert}))test(name,fn);
