import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto,createHash} from 'node:crypto';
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
import * as H from '../../dashboard/implementation_delivery_skill_shadow_roster.js';
import * as V from '../../dashboard/implementation_delivery_skill_shadow_return.js';
import * as A from '../../dashboard/implementation_delivery_acceptance.js';
import {createObserver} from '../../shared/native_client_observation.mjs';
import {bundleBody} from '../../shared/native_client_observation_bundle.mjs';
import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';
import {mixedFixtures} from './fixtures/implementation_delivery_skill_mixed_review.mjs';
import {mixedFleetFixtures} from './fixtures/implementation_delivery_skill_mixed_fleet.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

import {shadowReturnFixtures} from './fixtures/implementation_delivery_skill_shadow_return.mjs';

export function shadowReturnCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,assert,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText}){
  const {setup,withAcceptance,entry,p,repin}=shadowReturnFixtures({S,Z,L,B,F,R,C,M,Q,J,H,V,A,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText});
  return [
    ['exact original preparation matches reviewed case and archived skill',async()=>{
      const {basis,specs,names}=await setup(),s=specs[0];
      const checked=await V.inspectCasePreparation(s.preparation,s.preparationPin,basis);
      assert.equal(checked.case.case_id,s.preparation.case_id);
      assert.equal(await V.inspectReviewedToolNames(s.preparation,names,basis,s.preparationPin),true);
      await assert.rejects(()=>V.inspectReviewedToolNames(s.preparation,['Write'],basis,s.preparationPin));
    }],
    ['empty finalized native inventory remains an incomplete observation',async()=>{
      const {basis,specs}=await setup(),r=await V.makeCaseReturn(basis,specs[0],true);
      assert.equal(r.observation_status,'incomplete_observation');assert.equal(r.event_count,0);
      assert.equal(r.skill_invocation_verified,false);assert.equal(r.business_outcome_verified,false);
      await V.verifyCaseReturn(r,r.return_sha256,basis,specs[0]);
    }],
    ['missing cases remain explicit in the entire roster denominator',async()=>{
      const {basis,specs}=await setup(),e=await entry(basis,specs[0]);
      const r=await V.makeCaseReport(basis,[e],true);
      assert.equal(r.case_count,2);assert.equal(r.returned_case_count,1);assert.equal(r.missing_case_count,1);
      assert.equal(r.observation_counts.not_returned,1);assert.equal(r.observation_counts.incomplete_observation,1);
      await V.verifyCaseReport(r,r.report_sha256,basis,[e]);
      const all=await V.makeCaseReport(basis,[e,await entry(basis,specs[1])],true);
      assert.equal(all.missing_case_count,0);assert.equal(all.business_outcome_verified,false);
    }],
    ['wrong case audit package and preparation flags fail even after resealing',async()=>{
      const {basis,specs}=await setup(),s=specs[0];
      for(const delta of [{case_id:specs[1].preparation.case_id},{following_audit_sha256:p('0')},
        {skill_sha256:p('0')},{actual_shadow_test_authorized:true},{setup_file_sha256:p('0')},{observation_plan_file_sha256:p('0')}]){
        const bad=await repin(s.preparation,'preparation_sha256',delta);
        await assert.rejects(()=>V.inspectCasePreparation(bad,bad.preparation_sha256,basis));
      }
    }],
    ['other capture and independently wrong review pins fail',async()=>{
      const {basis,specs}=await setup(),s=specs[0],other=specs[1];
      await assert.rejects(()=>V.makeCaseReturn(basis,{...s,observation:other.observation,observationPin:other.observationPin,
        reviewPin:other.reviewPin,reviewFilePin:other.reviewFilePin},true));
      await assert.rejects(()=>V.makeCaseReturn(basis,{...s,reviewPin:p('0')},true));
      await assert.rejects(()=>V.makeCaseReturn(basis,{...s,reviewFilePin:p('0')},true));
    }],
    ['duplicate case cannot inflate returned population',async()=>{
      const {basis,specs}=await setup(),e=await entry(basis,specs[0]);
      await assert.rejects(()=>V.makeCaseReport(basis,[e,e],true));
    }],
    ['separate blind review remains unresolved and no semantic source claim',async()=>{
      const {basis,specs}=await setup(),spec=await withAcceptance(specs[0]),r=await V.makeCaseReturn(basis,spec,true);
      assert.equal(r.acceptance.grade_disposition,'unresolved');assert.equal(r.acceptance.original_source_check_spec_semantics_verified,false);
      assert.equal(r.case_source_association_verified,false);assert.equal(r.automatic_grade_performed,false);
      const bad=await repin(spec.acceptance.packet,'packet_sha256',{items:spec.acceptance.packet.items.map(i=>({...i,artifact_pins:{...i.artifact_pins,acceptance_rubric_sha256:p('0')}}))});
      await assert.rejects(()=>V.makeCaseReturn(basis,{...spec,acceptance:{...spec.acceptance,packet:bad,packetPin:bad.packet_sha256,returned:null,returnPin:null}},true));
    }],
    ['self resealed return and report cannot replace original evidence',async()=>{
      const {basis,specs}=await setup(),e=await entry(basis,specs[0]);
      const bad=await repin(e.returned,'return_sha256',{business_outcome_verified:true});
      await assert.rejects(()=>V.verifyCaseReturn(bad,bad.return_sha256,basis,e.spec));
      const report=await V.makeCaseReport(basis,[e],true),badReport=await repin(report,'report_sha256',{missing_case_count:0});
      await assert.rejects(()=>V.verifyCaseReport(badReport,badReport.report_sha256,basis,[e]));
    }],
    ['explicit reconciliation and review confirmation required',async()=>{
      const {basis,specs}=await setup();
      await assert.rejects(()=>V.makeCaseReturn(basis,specs[0],false));
      await assert.rejects(()=>V.makeCaseReport(basis,[],false));
      const r=await V.makeCaseReport(basis,[],true);assert.equal(r.missing_case_count,r.case_count);
    }]
  ];
}
for(const [name,fn] of shadowReturnCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,assert,createObserver,bundleBody,
  remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText:text=>createHash('sha256').update(text).digest('hex')}))test(name,fn);
