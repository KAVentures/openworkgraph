import test from 'node:test';
import assert from 'node:assert/strict';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
import * as R from '../../dashboard/implementation_delivery_skill_remediation.js';
import * as C from '../../dashboard/implementation_delivery_skill_batch.js';
import * as M from '../../dashboard/implementation_delivery_skill_mixed_review.js';
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';

import {mixedFixtures} from './fixtures/implementation_delivery_skill_mixed_review.mjs';

export function mixedCases({S,Z,L,B,F,R,C,M,assert}){
  const {make,p,repin}=mixedFixtures({S,Z,L,B,F,R,C,M,remediationFixtures});
  async function inspect(f,v,pin=null){return (await M.inspectMixedReviewBundle(v,v.review_bundle_sha256,f.plan.plan_sha256,f.inputs,pin)).review;}
  async function change(f,v,updates){return inspect(f,await repin(v,'review_bundle_sha256',updates));}
  return [
    ['complete ordered return reconstructs both receipts',async()=>{const f=await make(),v=await f.bundle(),r=await inspect(f,v,f.receipt.receipt_sha256);
      assert.equal(r.exact_original_nested_receipt_count,2);assert.equal(r.exact_original_outer_step_receipt_count,2);assert.equal(r.original_final_receipt_recomputed,true);assert.equal(r.independent_final_receipt_pin_matched,true);assert.equal(r.actual_remediation_execution_verified,false);}],
    ['final independent pin optional but never assumed',async()=>{const f=await make(),r=await inspect(f,await f.bundle());assert.equal(r.original_final_receipt_recomputed,true);assert.equal(r.independent_final_receipt_pin_matched,false);}],
    ['partial batch completion remains distinct from upgrade',async()=>{const f=await make(),r=await inspect(f,await f.bundle({completed:1}));assert.equal(r.exact_original_outer_step_receipt_count,1);assert.equal(r.original_final_receipt_recomputed,false);}],
    ['nested completion without outer receipt stays incomplete',async()=>{const f=await make(),r=await inspect(f,await f.bundle({completed:1,innerOnly:true,current:f.final}));assert.equal(r.exact_original_nested_receipt_count,2);assert.equal(r.exact_original_outer_step_receipt_count,1);assert.equal(r.original_final_receipt_recomputed,false);assert.equal(r.current_declared_complete_selected_state_matches_expected_final,true);}],
    ['historical receipt survives declared later drift',async()=>{const f=await make(),r=await inspect(f,await f.bundle({current:f.before}));assert.equal(r.original_final_receipt_recomputed,true);assert.equal(r.current_declared_complete_selected_state_matches_expected_final,false);}],
    ['wrong independent final pin refused',async()=>{const f=await make();await assert.rejects(async()=>inspect(f,await f.bundle(),p('f')));}],
    ['independent final pin cannot certify incomplete return',async()=>{const f=await make();await assert.rejects(async()=>inspect(f,await f.bundle({completed:1}),f.receipt.receipt_sha256));}],
    ['reordered step documents refused even when resealed',async()=>{const f=await make(),v=await f.bundle();await assert.rejects(()=>change(f,v,{steps:v.steps.slice().reverse()}));}],
    ['changed nested individual receipt refused',async()=>{const f=await make(),v=await f.bundle(),d=v.steps[0];await assert.rejects(()=>change(f,v,{steps:[{...d,nested_artifacts:{...d.nested_artifacts,individual_receipts:[]}},v.steps[1]]}));}],
    ['changed upgrade preview refused',async()=>{const f=await make(),v=await f.bundle();await assert.rejects(()=>change(f,v,{steps:[v.steps[0],{...v.steps[1],preview:{...v.steps[1].preview,name:'other'}}]}));}],
    ['forged authority refused even with valid outer hash',async()=>{const f=await make(),v=await f.bundle();await assert.rejects(()=>change(f,v,{execution_authorized:true}));}],
    ['unrelated private material refused',async()=>{const f=await make(),v=await f.bundle();await assert.rejects(()=>change(f,v,{private_backup:'not allowed'}));}],
    ['forged inspection counters refused after resealing',async()=>{const f=await make(),v=await f.bundle(),j=await repin(v.inspection,'inspection_sha256',{exact_retained_step_receipt_count:1});await assert.rejects(()=>change(f,v,{inspection:j,inspection_sha256:j.inspection_sha256}));}],
    ['wrong independently retained plan pin refused',async()=>{const f=await make();await assert.rejects(()=>M.inspectMixedPlan(f.plan,p('a'),f.inputs));}],
    ['derived review can be recomputed against original bundle',async()=>{const f=await make(),v=await f.bundle(),r=await inspect(f,v);await M.verifyMixedReturnReview(r,r.review_sha256,v,v.review_bundle_sha256,f.plan.plan_sha256,f.inputs);}]
  ];
}
for(const [name,fn] of mixedCases({S,Z,L,B,F,R,C,M,assert}))test(name,fn);
