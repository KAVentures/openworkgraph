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

import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as X from '../../dashboard/implementation_delivery_skill_shadow_checkpoint.js';
import {shadowReturnFixtures} from './fixtures/implementation_delivery_skill_shadow_return.mjs';

export function reviewCheckpointCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,X,assert,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText}){
  const {setup,withAcceptance,entry,p,repin}=shadowReturnFixtures({S,Z,L,B,F,R,C,M,Q,J,H,V,A,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText});
  async function one(){const {basis,specs}=await setup(),e=await entry(basis,specs[0]),entries=[e],report=await V.makeCaseReport(basis,entries,true);return {basis,specs,e,entries,report};}
  async function checkpoint(g){return X.makeEvidenceCheckpoint(g.basis,g.entries,g.report,g.report.report_sha256,true);}
  async function implementation(g){return D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,true);}
  function selected(review,action='repeat_shadow_case'){
    const s=review.skills[0];
    return {reviewer_id:'implementation_reviewer',review_record_sha256:p('8'),selected_actions:[
      {skill_name:s.skill_name,desired_package_sha256:s.desired_package_sha256,action,owner_id:'owner_a',action_review_sha256:p('9'),declared_due_minute:null}]};
  }
  return [
    ['complete implementation review retains all missing and incomplete cases',async()=>{
      const g=await one(),r=await implementation(g);
      assert.equal(r.case_count,2);assert.equal(r.returned_case_count,1);
      assert.equal(r.case_state_counts.complete_missing_evidence,2);assert.equal(r.skill_state_counts.complete_missing_evidence,2);
      assert.equal(r.skill_state_counts.candidate_for_separate_company_review,0);
      assert.equal(r.production_approval_granted,false);assert.equal(r.business_outcome_verified,false);
      await D.verifyImplementationReview(r,r.review_sha256,g.basis,g.entries,g.report,g.report.report_sha256);
      assert(r.rows.some(c=>c.reasons.some(v=>v.code==='missing_case_return')));
    }],
    ['selected follow-up action is bound to the exact skill and evidence',async()=>{
      const g=await one(),r=await implementation(g),spec=selected(r);
      const h=await D.makeImplementationActionHandoff(g.basis,g.entries,g.report,g.report.report_sha256,r,r.review_sha256,spec,true);
      assert.equal(h.selected_skill_count,1);assert.equal(h.rows[0].action,'repeat_shadow_case');
      assert.equal(h.production_approval_granted,false);assert.equal(h.rows[0].company_approval_granted,false);
      await D.verifyImplementationActionHandoff(h,h.handoff_sha256,g.basis,g.entries,g.report,g.report.report_sha256,r,r.review_sha256);
      for(const changes of [{action:'prepare_company_review'},{desired_package_sha256:p('0')},{declared_due_minute:-1},{owner_id:'../unsafe'}]){
        await assert.rejects(()=>D.makeImplementationActionHandoff(g.basis,g.entries,g.report,g.report.report_sha256,r,r.review_sha256,
          {...spec,selected_actions:[{...spec.selected_actions[0],...changes}]},true));
      }
    }],
    ['rehashed review cannot suppress missing evidence or grant authority',async()=>{
      const g=await one(),r=await implementation(g);
      for(const changes of [{production_approval_granted:true},{case_count:1},{rows:r.rows.slice(0,1)}]){
        const bad=await repin(r,'review_sha256',changes);
        await assert.rejects(()=>D.verifyImplementationReview(bad,bad.review_sha256,g.basis,g.entries,g.report,g.report.report_sha256));
      }
      await assert.rejects(()=>D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,false));
    }],
    ['private evidence envelope is exact, independently pinned and reconstructable',async()=>{
      const g=await one(),e=await X.makeCaseEvidenceEnvelope(g.basis,g.e,true);
      assert.equal(e.contains_sensitive_minimized_observation_events,true);assert.equal(e.original_private_project_bundle_included,false);
      assert.equal(e.external_sharing_authorized,false);
      const result=await X.inspectCaseEvidenceEnvelope(g.basis,e,e.envelope_sha256);assert(S.equal(result,g.e));
      await assert.rejects(()=>X.inspectCaseEvidenceEnvelope(g.basis,e,p('0')));
      await assert.rejects(()=>X.makeCaseEvidenceEnvelope(g.basis,g.e,false));
      const bad=await repin(e,'envelope_sha256',{business_outcome_verified:true});
      await assert.rejects(()=>X.inspectCaseEvidenceEnvelope(g.basis,bad,bad.envelope_sha256));
    }],
    ['checkpoint restores complete original case population including missing cases',async()=>{
      const g=await one(),{checkpoint:c,envelopes}=await checkpoint(g);
      assert.equal(c.case_count,2);assert.equal(c.retained_case_count,1);assert.equal(c.missing_case_count,1);
      assert.equal(c.contains_sensitive_minimized_observation_events,false);assert.equal(envelopes.length,1);
      assert(!S.canonical(c).includes('review_json'));assert(!S.canonical(c).includes('original_evidence'));
      const restored=await X.restoreEvidenceCheckpoint(g.basis,c,c.checkpoint_sha256,envelopes.map(e=>({envelope:e,envelopePin:e.envelope_sha256})),true);
      assert.equal(restored.report.report_sha256,g.report.report_sha256);assert(S.equal(restored.entries,g.entries));
      await X.inspectCheckpointIndex(g.basis,c,c.checkpoint_sha256);
    }],
    ['missing, duplicate and wrong envelope pins refuse full restoration',async()=>{
      const g=await one(),{checkpoint:c,envelopes}=await checkpoint(g),choice={envelope:envelopes[0],envelopePin:envelopes[0].envelope_sha256};
      for(const items of [[],[choice,choice],[{...choice,envelopePin:p('0')}]]){
        await assert.rejects(()=>X.restoreEvidenceCheckpoint(g.basis,c,c.checkpoint_sha256,items,true));
      }
      await assert.rejects(()=>X.restoreEvidenceCheckpoint(g.basis,c,c.checkpoint_sha256,[choice],false));
    }],
    ['changed checkpoint population, authority, and report pins fail closed',async()=>{
      const g=await one(),{checkpoint:c,envelopes}=await checkpoint(g),choice={envelope:envelopes[0],envelopePin:envelopes[0].envelope_sha256};
      for(const changes of [{case_count:1},{missing_case_count:0},{external_sharing_authorized:true},{rows:c.rows.slice().reverse()}]){
        const bad=await repin(c,'checkpoint_sha256',changes);
        await assert.rejects(()=>X.inspectCheckpointIndex(g.basis,bad,bad.checkpoint_sha256));
      }
      const wrong=await repin(c,'checkpoint_sha256',{case_report_sha256:p('0')});
      await assert.rejects(()=>X.restoreEvidenceCheckpoint(g.basis,wrong,wrong.checkpoint_sha256,[choice],true));
    }],
    ['single case import cannot replace an existing different return without exact prior pin',async()=>{
      const g=await one(),old=await X.makeCaseEvidenceEnvelope(g.basis,g.e,true);
      const second=await entry(g.basis,{...g.specs[0],reviewRecordPin:p('a')});
      const newer=await X.makeCaseEvidenceEnvelope(g.basis,second,true);
      const imported=await X.mergeCaseEvidence(g.basis,[],old,old.envelope_sha256,null,true);
      assert.equal(imported.entries.length,1);assert.equal(imported.replaced_return_sha256,null);
      await X.mergeCaseEvidence(g.basis,imported.entries,old,old.envelope_sha256,null,true);
      await assert.rejects(()=>X.mergeCaseEvidence(g.basis,imported.entries,newer,newer.envelope_sha256,null,true));
      await assert.rejects(()=>X.mergeCaseEvidence(g.basis,imported.entries,newer,newer.envelope_sha256,p('0'),true));
      const updated=await X.mergeCaseEvidence(g.basis,imported.entries,newer,newer.envelope_sha256,g.e.returnPin,true);
      assert.equal(updated.entries[0].returnPin,second.returnPin);assert.equal(updated.replaced_return_sha256,g.e.returnPin);
    }],
    ['checkpoint for empty population can be restored without any evidence files',async()=>{
      const {basis}=await setup(),report=await V.makeCaseReport(basis,[],true);
      const result=await X.makeEvidenceCheckpoint(basis,[],report,report.report_sha256,true);
      assert.equal(result.checkpoint.retained_case_count,0);assert.equal(result.envelopes.length,0);
      const restored=await X.restoreEvidenceCheckpoint(basis,result.checkpoint,result.checkpoint.checkpoint_sha256,[],true);
      assert.equal(restored.report.report_sha256,report.report_sha256);assert.equal(restored.entries.length,0);
    }],
    ['blind descriptions are private envelope material, not checkpoint material',async()=>{
      const {basis,specs}=await setup(),e=await entry(basis,await withAcceptance(specs[0])),entries=[e],report=await V.makeCaseReport(basis,entries,true);
      const {checkpoint:c,envelopes}=await X.makeEvidenceCheckpoint(basis,entries,report,report.report_sha256,true);
      assert.equal(envelopes[0].may_contain_private_blind_reference_descriptions,true);
      assert(S.canonical(envelopes[0]).includes('Opaque reference'));
      assert(!S.canonical(c).includes('Opaque reference'));
      const r=await D.makeImplementationReview(basis,entries,report,report.report_sha256,true);
      assert(!S.canonical(r).includes('Opaque reference'));assert(r.rows.some(x=>x.reasons.some(q=>q.code==='unresolved_independent_grade')));
    }]
  ];
}
for(const [name,fn] of reviewCheckpointCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,X,assert,createObserver,bundleBody,
  remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText:text=>createHash('sha256').update(text).digest('hex')}))test(name,fn);
