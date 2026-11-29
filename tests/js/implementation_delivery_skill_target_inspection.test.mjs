import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as R from '../../dashboard/implementation_delivery_skill_release_review.js';
import * as T from '../../dashboard/implementation_delivery_skill_target_inspection.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
import {releaseFixtures} from './fixtures/implementation_delivery_skill_release_review.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

import {targetFixtures} from './fixtures/implementation_delivery_skill_target_inspection.mjs';

export function targetInspectionCases({S,D,P,R,T,assert,portfolioFixtures,releaseFixtures}){
  const {p,state,repin,project,append,policy,decision,bundle,retain,basis,scenario,requestSpec,request,observed,capture,row}=
    targetFixtures({S,D,P,R,T,portfolioFixtures,releaseFixtures});
  async function review(g,x,r,c,at=144){return T.makeTargetReview(await basis(g,x.h,at),r,r.request_sha256,c,true);}
  return [
    ['target request binds current exact release and fixed complete file scope',async()=>{
      const {b}=await scenario(),r=await request(b);
      assert.equal(r.target_client,'claude_code');assert.equal(r.original_shadow_artifact_only,true);assert.equal(r.execution_authorized,false);
      assert.equal(r.configuration_expectations.length,T.CONFIG_SLOTS.length);
      assert.equal(T.selectedTargetPaths(r)[0].relative_path,'.claude/skills/draft-invoice/SKILL.md');
      assert(!S.canonical(r).includes('review-invoice'));assert.equal(r.user_and_managed_settings_not_covered,true);
      await T.inspectTargetRequest(r,r.request_sha256);await T.verifyTargetRequest(b,r,r.request_sha256);
    }],
    ['explicit complete configuration expectations and distinct target required',async()=>{
      const {b}=await scenario(),rows=requestSpec().configuration_expectations;
      for(const changes of [{target_id:'project_a'},{skill_name:'review-invoice'},{declared_issued_minute:139},{declared_issued_minute:150},
        {configuration_expectations:rows.slice(1)},{configuration_expectations:rows.slice().reverse()},
        {configuration_expectations:[{...rows[0],slot:'../../secret'},...rows.slice(1)]},
        {configuration_expectations:[{...rows[0],expected_sha256:null,expected_bytes:0},...rows.slice(1)]},
        {maximum_capture_age_minutes:0}]){
        await assert.rejects(()=>request(b,changes));
      }
    }],
    ['historical request cannot be forged even with independently resealed shape',async()=>{
      const {b}=await scenario(),r=await request(b),forged=await repin(r,'request_sha256',{desired_skill_sha256:p('0')});
      await T.inspectTargetRequest(forged,forged.request_sha256);
      await assert.rejects(()=>T.verifyTargetRequest(b,forged,forged.request_sha256));
      const wrong=await repin(r,'request_sha256',{execution_authorized:true});
      await assert.rejects(()=>T.inspectTargetRequest(wrong,wrong.request_sha256));
      const prefix=await repin(r,'request_sha256',{release_history_event_count:2});
      await assert.rejects(()=>T.verifyTargetRequest(b,prefix,prefix.request_sha256));
    }],
    ['private target binding is pinned and contains no root path',async()=>{
      const v=await T.makeTargetBinding({target_id:'target_a',nonce:p('1'),root_tag_sha256:p('2')},true);
      await T.inspectTargetBinding(v,v.binding_sha256);assert.equal(v.root_path_included,false);
      assert.equal(v.private_binding_only,true);assert(!Object.hasOwn(v,'path'));
      const forged=await repin(v,'binding_sha256',{root_path_included:true});
      await assert.rejects(()=>T.inspectTargetBinding(forged,forged.binding_sha256));
      await assert.rejects(()=>T.makeTargetBinding({target_id:'target_a',nonce:'invalid',root_tag_sha256:p('2')},true));
    }],
    ['exact read-only capture includes no raw contents or private binding',async()=>{
      const {b}=await scenario(),r=await request(b),{capture:c,capture_sha256:h}=await capture(r);
      assert.equal(c.all_selected_file_expectations_match,true);assert.equal(c.capture_within_original_declared_release_window,true);
      assert.equal(c.original_file_contents_included,false);assert.equal(c.private_target_binding_included,false);
      assert.equal(c.atomic_snapshot_verified,false);assert.equal(c.deployment_verified,false);
      await T.inspectTargetCapture(r,r.request_sha256,c,h);
    }],
    ['file mismatches distinguish absent, unexpected, changed and unsafe observations',async()=>{
      const {b}=await scenario(),r=await request(b),o=observed(r).map(x=>x.slot==='skill'?{...x,observed_sha256:p('0')}:
        x.slot==='project_settings'?{...x,file_state:'absent',observed_sha256:null,observed_bytes:null}:
        x.slot==='project_mcp'?{...x,file_state:'present',observed_sha256:p('9'),observed_bytes:2}:
        x.slot==='project_local_settings'?{...x,file_state:'unreadable_or_unsafe'}:x);
      const {capture:c}=await capture(r,{observations:o,skill_directory_state:'unexpected_members'});
      assert.equal(c.all_selected_file_expectations_match,false);
      const by=Object.fromEntries(c.rows.map(x=>[x.slot,x.match_state]));
      assert.equal(by.skill,'different_bytes');assert.equal(by.project_settings,'missing_expected');
      assert.equal(by.project_mcp,'unexpected_present');assert.equal(by.project_local_settings,'unreadable_or_unsafe');
    }],
    ['exact configuration bytes and skill directory inventory both matter',async()=>{
      const {b}=await scenario(),r=await request(b),o=observed(r);
      const {capture:c}=await capture(r,{observations:o.map(x=>x.slot==='project_settings'?{...x,observed_bytes:13}:x)});
      assert.equal(c.rows.find(x=>x.slot==='project_settings').match_state,'different_bytes');
      const extra=await capture(r,{skill_directory_state:'unexpected_members'});assert.equal(extra.capture.all_selected_file_expectations_match,false);
      await assert.rejects(()=>capture(r,{skill_directory_state:'absent'}));
      await assert.rejects(()=>capture(r,{observations:o.map(x=>x.slot==='skill'?{...x,file_state:'absent',observed_sha256:null,observed_bytes:null}:x)}));
    }],
    ['incomplete, duplicate, malformed and unsupported observed data refused',async()=>{
      const {b}=await scenario(),r=await request(b),o=observed(r);
      for(const changes of [{observations:o.slice(1)},{observations:[o[0],o[0],...o.slice(2)]},
        {observations:[{...o[0],observed_bytes:T.MAX_READ_BYTES+1},...o.slice(1)]},
        {observations:[{...o[0],file_state:'absent'},...o.slice(1)]},
        {observations:[{...o[0],raw_contents:'PRIVATE'},...o.slice(1)]},
        {declared_capture_started_minute:139},{declared_capture_finished_minute:140},{run_id:'invalid'}]){
        await assert.rejects(()=>capture(r,changes));
      }
    }],
    ['capture can retain evidence after declared release window without authorizing execution',async()=>{
      const {b}=await scenario(),r=await request(b),{capture:c}=await capture(r,{declared_capture_started_minute:150,declared_capture_finished_minute:151});
      assert.equal(c.capture_within_original_declared_release_window,false);assert.equal(c.execution_authorized,false);
    }],
    ['fresh matching review remains distinct from production permission and deployment',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),c=await capture(r),v=await review(g,x,r,[c]);
      assert.equal(v.target_review_state,'selected_files_match_current_declared_expectation');
      assert.equal(v.latest_capture_age_minutes,2);assert.equal(v.latest_selected_files_match,true);
      assert.equal(v.effective_client_configuration_verified,false);assert.equal(v.skill_invocation_verified,false);
      const current=await basis(g,x.h,144);await T.verifyTargetReview(current,r,r.request_sha256,[c],v,v.review_sha256);
      const unknown=await review(g,x,r,[]);assert.equal(unknown.target_review_state,'awaiting_target_observation');assert.equal(unknown.latest_selected_files_match,null);
    }],
    ['repeated captures identify drift and preserve historical discrepancies',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),a=await capture(r),o=observed(r);
      const changed=await capture(r,{run_id:'2'.repeat(32),declared_capture_started_minute:143,declared_capture_finished_minute:143,
        observations:o.map(q=>q.slot==='project_settings'?{...q,observed_sha256:p('f')}:q)});
      const repaired=await capture(r,{run_id:'3'.repeat(32),declared_capture_started_minute:144,declared_capture_finished_minute:144});
      const v=await review(g,x,r,[a,changed]);assert.equal(v.target_review_state,'selected_file_discrepancy');
      assert.equal(v.rows[1].observed_file_changes[0].slot,'project_settings');
      assert.equal(v.rows[1].observed_file_changes[0].observed_digest_changed,true);
      const next=await review(g,x,r,[a,changed,repaired]);assert.equal(next.target_review_state,'selected_files_match_current_declared_expectation');
      assert.equal(next.historical_discrepancy_capture_count,1);assert.equal(next.rows[2].observed_file_changes.length,1);
    }],
    ['old matching observations and expired release are separately unresolved',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),c=await capture(r);
      assert.equal((await review(g,x,r,[c],146)).target_review_state,'declared_capture_stale');
      const expired=await review(g,x,r,[c],150);
      assert.equal(expired.target_review_state,'release_record_no_longer_current');assert.equal(expired.current_release_state,'declared_release_expired');
      assert.equal(expired.latest_selected_files_match,true);
    }],
    ['suspension and new project evidence invalidate original target release record',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),c=await capture(r);
      const suspended=await decision(x.d,[],{decision:'suspend',declared_decision_minute:143,declared_valid_until_minute:null,
        supersedes_decision_sha256:x.v.decision_sha256}),returnValue=await bundle(x.d,[],suspended),h=await retain(g,x.h,returnValue,144);
      const current=await basis(g,h,145);await T.verifyTargetRequest(current,r,r.request_sha256);
      const v=await T.makeTargetReview(current,r,r.request_sha256,[c],true);
      assert.equal(v.target_review_state,'release_record_no_longer_current');assert.equal(v.current_release_state,'declared_suspended');
      const newProject=await project(g.s,{names:['draft-invoice'],assigned:true,statuses:{'draft-invoice':state[1]},reviewPin:p('f'),minute:143});
      const l=await append(g.s,g.l,newProject,144),next=await basis({...g,l},x.h,145);
      const stale=await T.makeTargetReview(next,r,r.request_sha256,[c],true);
      assert.equal(stale.current_release_state,'prior_decision_stale');assert.equal(stale.target_review_state,'release_record_no_longer_current');
    }],
    ['policy change preserves historical request but invalidates current declaration',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),c=await capture(r),pol=await policy({policy_id:'policy_v2',policy_record_sha256:p('8')});
      const h=await R.rebindReleaseHistory(g.s,g.s.scope_sha256,g.l,g.l.ledger_sha256,g.pol,g.pol.policy_sha256,x.h,x.h.history_sha256,pol,pol.policy_sha256,true);
      const next=await basis({...g,pol},h,145);
      await T.verifyTargetRequest(next,r,r.request_sha256);
      const v=await T.makeTargetReview(next,r,r.request_sha256,[c],true);assert.equal(v.target_review_state,'release_record_no_longer_current');
      await assert.rejects(()=>request(next,{declared_issued_minute:145}));
    }],
    ['checkpoint restores exact append-only observations and rejects duplicate or reversed captures',async()=>{
      const {g,x,b}=await scenario(),r=await request(b),a=await capture(r),
        c=await capture(r,{run_id:'2'.repeat(32),declared_capture_started_minute:143,declared_capture_finished_minute:143});
      const old=await T.makeTargetCheckpoint(r,r.request_sha256,[a],true),next=await T.makeTargetCheckpoint(r,r.request_sha256,[a,c],true);
      await T.inspectTargetCheckpoint(next,next.checkpoint_sha256);assert(T.extendsTargetCheckpoint(old,next));assert(!T.extendsTargetCheckpoint(next,old));
      assert.equal(next.original_private_target_binding_included,false);
      await assert.rejects(()=>T.makeTargetCheckpoint(r,r.request_sha256,[a,a],true));
      await assert.rejects(()=>T.makeTargetCheckpoint(r,r.request_sha256,[c,a],true));
      await assert.rejects(()=>review(g,x,r,[a,c],142));
      const forged=await repin(next,'checkpoint_sha256',{capture_count:1});
      await assert.rejects(()=>T.inspectTargetCheckpoint(forged,forged.checkpoint_sha256));
    }],
    ['explicit confirmation required for request, binding, capture, checkpoint and review',async()=>{
      const {b}=await scenario(),r=await request(b);
      await assert.rejects(()=>T.makeTargetRequest(b,requestSpec(),false));
      await assert.rejects(()=>T.makeTargetBinding({target_id:'target_a',nonce:p('1'),root_tag_sha256:p('2')},false));
      await assert.rejects(()=>T.makeTargetCapture(r,r.request_sha256,{},false));
      await assert.rejects(()=>T.makeTargetCheckpoint(r,r.request_sha256,[],false));
      await assert.rejects(()=>T.makeTargetReview(b,r,r.request_sha256,[],false));
    }]
  ];
}
for(const [name,fn] of targetInspectionCases({S,D,P,R,T,assert,portfolioFixtures,releaseFixtures}))test(name,fn);
