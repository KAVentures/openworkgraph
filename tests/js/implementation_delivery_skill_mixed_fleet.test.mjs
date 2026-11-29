import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
import * as R from '../../dashboard/implementation_delivery_skill_remediation.js';
import * as C from '../../dashboard/implementation_delivery_skill_batch.js';
import * as M from '../../dashboard/implementation_delivery_skill_mixed_review.js';
import * as Q from '../../dashboard/implementation_delivery_skill_followup.js';
import * as J from '../../dashboard/implementation_delivery_skill_mixed_fleet.js';
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';
import {mixedFixtures} from './fixtures/implementation_delivery_skill_mixed_review.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function mixedFleetCases({S,Z,L,B,F,R,C,M,Q,J,assert,remediationFixtures,mixedFixtures}){
  const {make,p,repin}=mixedFixtures({S,Z,L,B,F,R,C,M,remediationFixtures});
  const {FLAGS}=remediationFixtures({S,Z,L,B,F,R});
  async function checkpoint(i,ledger=i.ledger,minute=i.report.declared_review_minute){
    const r=await F.reviewFleet(i.scope,i.scopePin,ledger,ledger.ledger_sha256,minute,true);
    return F.makeFleetCheckpoint(i.scope,i.scopePin,ledger,ledger.ledger_sha256,r,r.report_sha256,true);
  }
  async function scenario(){
    const f=await make(),i=f.fixture.inputs,cp=await checkpoint(i);
    const baseline=await Q.makeFollowupBaseline(i.library,i.libraryPin,cp,cp.checkpoint_sha256,f.coordinatorPlan,f.coordinatorPlan.plan_sha256,true);
    const inputs={library:i.library,libraryPin:i.libraryPin,baseline,baselinePin:baseline.baseline_sha256,
      following:cp,followingPin:cp.checkpoint_sha256,preparations:[]};
    const ledger=await J.makeMixedFleetLedger(inputs,[],true);
    return {f,i,cp,inputs,ledger};
  }
  async function following(g,audit=g.f.final,minute=140,captured=135){
    const scope=g.i.scope,old=g.i.ledger.returns.find(r=>r.project_id==='project_a'),
      request=await F.makeFleetAuditRequest(scope,scope.scope_sha256,'project_a',true);
    const capture=await S.seal(F.CAPTURE,{scope_sha256:scope.scope_sha256,request_sha256:request.request_sha256,project_id:'project_a',
      operator_id:'operator_a',run_id:'3'.repeat(32),declared_capture_minute:captured,audit,audit_sha256:audit.audit_sha256,
      fresh_local_read_declared:true,local_clock_independently_verified:false,includes_private_instruction_text:false,...FLAGS},'capture_sha256');
    const ret=await F.prepareFleetReturn(scope,scope.scope_sha256,capture,capture.capture_sha256,
      {declared_received_minute:captured,supersedes_return_sha256:old.return_sha256},true);
    const ledger=await F.appendFleetReturn(g.i.ledger,g.i.ledger.ledger_sha256,scope,scope.scope_sha256,ret,ret.return_sha256,true);
    const cp=await checkpoint(g.i,ledger,minute);
    return {...g.inputs,following:cp,followingPin:cp.checkpoint_sha256};
  }
  async function spec(g,options={}){
    const v=options.bundle??await g.f.bundle(options);
    return {project_id:'project_a',declared_received_minute:options.minute??136,supersedes_return_sha256:options.prior??null,
      review_bundle:v,review_bundle_sha256:v.review_bundle_sha256,mixed_plan_sha256:g.f.plan.plan_sha256,
      preparation_sha256:g.f.inputs.preparationPin,independent_final_receipt_sha256:options.independent===true?g.f.receipt.receipt_sha256:null};
  }
  async function append(g,ledger=g.ledger,options={}){
    return J.appendMixedFleetReturn(g.inputs,ledger,ledger.ledger_sha256,await spec(g,options),true);
  }
  async function report(g,ledger,inputs){return (await J.reviewMixedFleet(inputs,ledger,ledger.ledger_sha256,true)).report;}
  function row(r,name){return r.rows.find(x=>x.project_id==='project_a'&&x.skill_name===name);}
  function handoffSpec(r){
    const selected=r.rows.filter(x=>x.shadow_design_state==='candidate_for_separate_shadow_design');
    return {project_id:'project_a',reviewer_id:'reviewer_a',review_record_sha256:p('b'),
      selected_skills:selected.map(x=>({skill_name:x.skill_name,desired_package_sha256:x.desired_package_sha256,case_selection_review_sha256:p('c')}))};
  }
  return [
    ['empty ledger preserves complete original assignment and eligible project population',async()=>{
      const g=await scenario(),r=await report(g,g.ledger,g.inputs);
      assert.equal(r.assignment_count,4);assert.equal(r.eligible_project_count,1);assert.equal(r.preview_operation_count,2);
      assert.equal(r.project_receipt_counts.no_mixed_return,1);assert.equal(r.step_receipt_assignment_counts.no_mixed_return,2);
      assert.equal(r.shadow_design_counts.requires_mixed_return,2);assert.equal(r.shadow_design_counts.not_applicable,2);
      assert.equal(r.candidate_for_separate_shadow_design_count,0);
      assert.equal(r.execution_authorized,false);
      await J.inspectMixedFleetLedger(g.inputs,g.ledger,g.ledger.ledger_sha256);
    }],
    ['complete independently pinned journal and fresh matching fleet audit create design candidates only',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{independent:true}),r=await report(g,l,i);
      assert.equal(r.project_receipt_counts.complete_receipt_independent_pin_matched,1);
      assert.equal(r.step_receipt_assignment_counts.outer_step_receipt_recomputed,2);
      assert.equal(r.declared_audit_agreement_counts.same_declared_audit,2);
      assert.equal(r.candidate_for_separate_shadow_design_count,2);assert.equal(r.actual_shadow_test_authorized,false);
      assert.equal(r.actual_remediation_execution_verified,false);assert.equal(r.skill_invocation_verified,false);
      assert.equal(r.business_outcome_verified,false);assert.equal(r.deployment_verified,false);
      await J.verifyMixedFleetReport(r,r.report_sha256,i,l,l.ledger_sha256);
      const h=await J.makeShadowDesignHandoff(i,l,l.ledger_sha256,r,r.report_sha256,handoffSpec(r),true);
      assert.equal(h.selected_skill_count,2);assert.equal(h.execution_authorized,false);assert.equal(h.actual_shadow_test_authorized,false);
      assert.equal(h.other_project_material_included,false);assert.equal(h.source_case_association_verified,false);
      assert(h.rows.every(x=>x.required_separate_reviews.includes('independent_output_and_source_outcome_review')));
      await J.verifyShadowDesignHandoff(h,h.handoff_sha256,i,l,l.ledger_sha256,r,r.report_sha256);
      for(const doc of [l,r,h])for(const value of ['PRIVATE library note','PRIVATE project note','Draft original invoice','Draft revised invoice','PRIVATE unrelated project instructions'])assert(!S.canonical(doc).includes(value));
    }],
    ['receipt with no independent final pin is not a shadow design candidate',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g),r=await report(g,l,i);
      assert.equal(r.project_receipt_counts.complete_receipt_no_independent_pin,1);
      assert.equal(r.shadow_design_counts.requires_independent_final_pin,2);
      assert.equal(r.candidate_for_separate_shadow_design_count,0);
    }],
    ['same original bundle may gain a final pin but cannot be replayed as a new observation',async()=>{
      const g=await scenario(),i=await following(g),v=await g.f.bundle(),l=await append(g,g.ledger,{bundle:v});
      await assert.rejects(()=>append(g,l,{bundle:v,minute:137,prior:l.returns[0].return_sha256}));
      const next=await append(g,l,{bundle:v,minute:137,prior:l.returns[0].return_sha256,independent:true});
      const r=await report(g,next,i);assert.equal(next.retained_return_count,2);assert.equal(next.current_return_project_count,1);
      assert.equal(r.candidate_for_separate_shadow_design_count,2);assert.equal(r.projects[0].retained_return_count,2);
      await assert.rejects(()=>append(g,next,{bundle:v,minute:138,prior:next.returns[1].return_sha256,independent:true}));
      await J.inspectMixedFleetLedger(g.inputs,next,next.ledger_sha256);
    }],
    ['partial return never implies completed missing or upgrade assignments',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{completed:1}),r=await report(g,l,i);
      assert.equal(r.project_receipt_counts.partial_or_missing_final_receipt,1);
      assert.equal(row(r,'customer-followup').step_receipt_state,'outer_step_receipt_recomputed');
      assert.equal(row(r,'invoice-review').step_receipt_state,'no_exact_nested_receipt');
      assert.equal(row(r,'customer-followup').shadow_design_state,'requires_independent_final_pin');
      assert.equal(row(r,'invoice-review').shadow_design_state,'requires_exact_outer_receipt');
    }],
    ['nested receipt alone remains distinguishable from outer receipt',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{completed:1,innerOnly:true,current:g.f.final}),r=await report(g,l,i);
      assert.equal(row(r,'invoice-review').step_receipt_state,'nested_only');
      assert.equal(r.candidate_for_separate_shadow_design_count,0);
    }],
    ['later returned incomplete evidence supersedes earlier completion without deleting history',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{independent:true}),next=await append(g,l,
        {completed:1,minute:137,prior:l.returns[0].return_sha256});
      const r=await report(g,next,i);assert.equal(r.retained_return_count,2);assert.equal(r.project_receipt_counts.partial_or_missing_final_receipt,1);
      assert.equal(r.candidate_for_separate_shadow_design_count,0);
      assert.equal(next.returns[0].independent_final_receipt_sha256,g.f.receipt.receipt_sha256);
    }],
    ['historical complete receipt and stale current fleet observation are separate',async()=>{
      const g=await scenario(),i=await following(g,g.f.final,210,135),l=await append(g,g.ledger,{independent:true}),r=await report(g,l,i);
      assert.equal(r.project_receipt_counts.complete_receipt_independent_pin_matched,1);
      assert.equal(r.shadow_design_counts.requires_fresh_exact_file_observation,2);
      assert.equal(r.declared_audit_agreement_counts.same_declared_audit,2);
    }],
    ['fresh exact fleet files but a different journal current audit require review',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{independent:true,current:g.f.before}),r=await report(g,l,i);
      assert.equal(r.declared_audit_agreement_counts.different_declared_audit,2);
      assert.equal(r.shadow_design_counts.requires_matching_declared_current_audit,2);
      assert.equal(r.causal_improvement_verified,false);
    }],
    ['a review cannot include mixed returns declared received after its review minute',async()=>{
      const g=await scenario(),l=await append(g);
      await assert.rejects(()=>report(g,l,g.inputs));
    }],
    ['retained original preparation and manually supplied preparation must match exactly',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g),original=g.f.inputs.preparation;
      const different=await repin(original,'preparation_sha256',{project_change_performed:true});
      await assert.rejects(()=>report(g,l,{...i,preparations:[{project_id:'project_a',receipt:different,receiptPin:different.preparation_sha256}]}));
      const r=await report(g,l,{...i,preparations:[{project_id:'project_a',receipt:original,receiptPin:original.preparation_sha256}]});
      assert.equal(r.assignment_count,4);
    }],
    ['reject unrelated project, independent pins and invalid received minute',async()=>{
      const g=await scenario(),s=await spec(g);
      for(const changed of [{project_id:'project_b'},{review_bundle_sha256:p('0')},{mixed_plan_sha256:p('0')},
        {preparation_sha256:p('0')},{independent_final_receipt_sha256:p('0')},{declared_received_minute:129},
        {declared_received_minute:136.5},{supersedes_return_sha256:p('0')}]){
        await assert.rejects(()=>J.appendMixedFleetReturn(g.inputs,g.ledger,g.ledger.ledger_sha256,{...s,...changed},true));
      }
    }],
    ['supersession is strict and project-specific; later bundle cannot overwrite history in place',async()=>{
      const g=await scenario(),l=await append(g),prev=l.returns[0].return_sha256;
      for(const options of [{completed:1,minute:136,prior:prev},{completed:1,minute:137,prior:p('0')},{completed:1,minute:137}]){
        await assert.rejects(()=>append(g,l,options));
      }
      const n=await append(g,l,{completed:1,minute:137,prior:prev});
      assert(S.equal(n.returns[0],l.returns[0]));
      const bad=await repin(n,'ledger_sha256',{returns:n.returns.slice().reverse()});
      await assert.rejects(()=>J.inspectMixedFleetLedger(g.inputs,bad,bad.ledger_sha256));
    }],
    ['rehashed ledger and entry authority tampering cannot pass exact recomputation',async()=>{
      const g=await scenario(),l=await append(g);
      const bad=await repin(l,'ledger_sha256',{approval_restored:true});
      await assert.rejects(()=>J.inspectMixedFleetLedger(g.inputs,bad,bad.ledger_sha256));
      const entry=await repin(l.returns[0],'return_sha256',{actual_remediation_execution_verified:true}),
        forged=await repin(l,'ledger_sha256',{returns:[entry]});
      await assert.rejects(()=>J.inspectMixedFleetLedger(g.inputs,forged,forged.ledger_sha256));
    }],
    ['shadow handoff refuses unrelated project, duplicate assignments, wrong package and stale review',async()=>{
      const g=await scenario(),i=await following(g),l=await append(g,g.ledger,{independent:true}),r=await report(g,l,i),s=handoffSpec(r);
      for(const changed of [{project_id:'project_b'},{selected_skills:[]},{selected_skills:[s.selected_skills[0],s.selected_skills[0]]},
        {selected_skills:[{...s.selected_skills[0],desired_package_sha256:p('0')}]},{review_record_sha256:''}]){
        await assert.rejects(()=>J.makeShadowDesignHandoff(i,l,l.ledger_sha256,r,r.report_sha256,{...s,...changed},true));
      }
      const newer=await append(g,l,{completed:1,minute:137,prior:l.returns[0].return_sha256});
      await assert.rejects(()=>J.makeShadowDesignHandoff(i,newer,newer.ledger_sha256,r,r.report_sha256,s,true));
      const h=await J.makeShadowDesignHandoff(i,l,l.ledger_sha256,r,r.report_sha256,{...s,selected_skills:[s.selected_skills[0]]},true);
      assert.equal(h.selected_skill_count,1);
      const fake=await repin(h,'handoff_sha256',{actual_shadow_test_authorized:true});
      await assert.rejects(()=>J.verifyShadowDesignHandoff(fake,fake.handoff_sha256,i,l,l.ledger_sha256,r,r.report_sha256));
    }],
    ['all operations require explicit confirmation',async()=>{
      const g=await scenario(),s=await spec(g);
      await assert.rejects(()=>J.makeMixedFleetLedger(g.inputs,[],false));
      await assert.rejects(()=>J.appendMixedFleetReturn(g.inputs,g.ledger,g.ledger.ledger_sha256,s,false));
      await assert.rejects(()=>J.reviewMixedFleet(g.inputs,g.ledger,g.ledger.ledger_sha256,false));
    }]
  ];
}
for(const [name,fn] of mixedFleetCases({S,Z,L,B,F,R,C,M,Q,J,assert,remediationFixtures,mixedFixtures}))test(name,fn);
