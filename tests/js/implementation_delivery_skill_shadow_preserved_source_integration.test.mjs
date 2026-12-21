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
import * as P from '../../dashboard/implementation_delivery_skill_shadow_preserved_source.js';
import {shadowReturnFixtures} from './fixtures/implementation_delivery_skill_shadow_return.mjs';

export function preservedSourceIntegrationCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,P,assert,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText}){
  const p=x=>x.repeat(64),resource='owg:r:'+'a'.repeat(32),output='synthetic draft only';
  const expected=new Map();
  function caseCustomizer(c){
    if(c.case_id!=='case_0')return {};
    const expectation=P.makeExpectation({case_id:c.case_id,skill_name:c.skill_name,source_type:'stripe_invoice',resource_ref:resource,
      expected_baseline_state:'open',source_scope_review_sha256:p('1')},true);
    const text=S.canonical(expectation)+'\n';expected.set(c.case_id,text);
    return {case_type:'representative',source_check_spec_sha256:hashText(text)};
  }
  function observationCustomizer({obs,plan,c,i}){
    if(c.case_id!=='case_0')return {events:[],outputPin:p('5')};
    const details=[
      ['SessionStart',{source:'startup'},1200],
      ['UserPromptExpansion',{expansion_type:'slash_command',command_name:plan.skill_name,command_source:'projectSettings',prompt:'/'+plan.skill_name+' sample'},1300],
      ['Stop',{last_assistant_message:output,stop_hook_active:false},1500],
      ['SessionEnd',{reason:'prompt_input_exit'},1600]
    ];
    const events=details.map(([hook_event_name,extra,observed_at_ms],j)=>obs.record(plan,plan.plan_sha256,
      {hook_event_name,session_id:'synthetic-session',permission_mode:'default',...extra},
      {event_id:'00000000-0000-4000-8000-'+String(100+i*10+j).padStart(12,'0'),
        observed_at_ms,resolved_cwd:'/local/project',payload_sha256:p('2')}));
    return {events,outputPin:hashText(output)};
  }
  const {setup,entry,repin}=shadowReturnFixtures({S,Z,L,B,F,R,C,M,Q,J,H,V,A,createObserver,bundleBody,remediationFixtures,mixedFixtures,
    mixedFleetFixtures,hashText,caseCustomizer,observationCustomizer});
  function receipt(state,time,patch={}){
    return S.canonical({format:'openworkgraph.source-state-receipt.v1',resource_ref:resource,source_type:'stripe_invoice',
      source_state_verified:true,verified_at:time,reason:'source_state_reported',read_only:true,
      verification_scope:'authenticated_provider_current_record_state',source_status_refresh_requested:true,
      case_association_verified:false,historical_case_facts_verified:false,business_policy_compliance_verified:false,business_outcomes_verified:false,
      agent_execution_authorized:false,provider:'stripe',provider_record_kind:'invoice',provider_reported_state:state,...patch})+'\n';
  }
  async function scenario(afterState='open',sourceReviewer='source_reviewer',afterTime='1970-01-01T00:00:01.900Z'){
    const {basis,specs}=await setup(),s=specs.find(x=>x.preparation.case_id==='case_0'),c=s.preparation;
    const originals={expectationJson:expected.get(c.case_id),beforeJson:receipt('open','1970-01-01T00:00:01.100Z'),
      afterJson:receipt(afterState,afterTime),reviewerId:sourceReviewer,reviewRecordPin:p('d')};
    const artifact_pins={reviewed_spec_sha256:p('0'),skill_sha256:c.skill_sha256,client_setup_sha256:c.setup_file_sha256,
      invocation_sha256:s.reviewFilePin,output_sha256:hashText(output),source_check_sha256:hashText(originals.afterJson),
      source_state_sha256:hashText(originals.beforeJson),acceptance_rubric_sha256:c.review_rubric_sha256};
    const packet=await S.seal(A.PACKET,{items:[{blind_id:'blind_case',reference_description:'Opaque reference',importance:'standard',artifact_pins}],
      arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,execution_authorized:false,external_sharing_authorized:false},'packet_sha256');
    const grade={blind_id:'blind_case',disposition:'reviewed',reviewed_minute:100,review_evidence_sha256:p('e'),
      artifact_matches_declared:Object.fromEntries(A.ARTIFACTS.map(k=>[k,true])),task_success:true,consequential_wrong_action:false,
      exception_handling_adequate:true,authorization_requirements_reviewed:true,rollback_reviewed:true,source_outcome_met:true};
    const returned=await A.makeReturn(packet,packet.packet_sha256,'independent_reviewer',[grade],true);
    const spec={...s,acceptance:{packet,packetPin:packet.packet_sha256,blindId:'blind_case',returned,returnPin:returned.return_sha256,
      source:null,sourcePin:null,associationReviewPin:p('f')}};
    const e=await entry(basis,spec),entries=[e],report=await V.makeCaseReport(basis,entries,true);
    const privateEvidence=await P.makePrivateSourceEvidence(basis,e,originals,true),sourceEvidence=[{privateEvidence,privateEvidencePin:privateEvidence.private_evidence_sha256}];
    return {basis,e,entries,report,originals,privateEvidence,sourceEvidence};
  }
  return [
    ['exact original before and after receipts join to frozen case and native session',async()=>{
      const g=await scenario(),c=g.privateEvidence.comparison;
      assert.equal(c.status,'reported_selected_state_matches');assert.equal(c.native_observation_consistent,true);
      assert.equal(c.absence_of_writes_verified,false);assert.equal(c.business_outcome_verified,false);
      await P.verifySourceComparison(c,c.comparison_sha256,g.basis,g.e,g.originals);
      await P.inspectPrivateSourceEvidence(g.privateEvidence,g.privateEvidence.private_evidence_sha256,g.basis,g.e);
      assert(!S.canonical(c).includes(resource));assert(!S.canonical(c).includes('1970-01-01T'));
      assert(S.canonical(g.privateEvidence).includes(resource));
    }],
    ['same-state review is candidate only; missing second case remains in denominator',async()=>{
      const g=await scenario(),r=await D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,true,g.sourceEvidence);
      assert.equal(r.case_count,2);assert.equal(r.preserved_source_comparison_count,1);
      const c=r.rows.find(x=>x.case_id==='case_0');
      assert.equal(c.review_state,'candidate_for_separate_company_review');assert.equal(c.absence_of_writes_verified,false);
      assert.equal(r.production_approval_granted,false);
      const no=await D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,true);
      assert.equal(no.rows.find(x=>x.case_id==='case_0').review_state,'complete_missing_evidence');
      await assert.rejects(()=>D.verifyImplementationReview(r,r.review_sha256,g.basis,g.entries,g.report,g.report.report_sha256));
      await D.verifyImplementationReview(r,r.review_sha256,g.basis,g.entries,g.report,g.report.report_sha256,g.sourceEvidence);
    }],
    ['changed source state and reviewer collisions remain visible',async()=>{
      for(const [state,reviewer,expected] of [['paid','source_reviewer','investigate_observed_risk'],['open','custodian','complete_missing_evidence']]){
        const g=await scenario(state,reviewer),r=await D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,true,g.sourceEvidence);
        assert.equal(r.rows.find(x=>x.case_id==='case_0').review_state,expected);
      }
    }],
    ['original source artifact exact bytes and independent evidence pin required',async()=>{
      const g=await scenario();
      for(const key of ['expectationJson','beforeJson','afterJson']){
        await assert.rejects(()=>P.makeSourceComparison(g.basis,g.e,{...g.originals,[key]:g.originals[key]+' '},true));
      }
      await assert.rejects(()=>P.inspectPrivateSourceEvidence(g.privateEvidence,p('0'),g.basis,g.e));
      const forged=await repin(g.privateEvidence,'private_evidence_sha256',{absence_of_writes_verified:true});
      await assert.rejects(()=>P.inspectPrivateSourceEvidence(forged,forged.private_evidence_sha256,g.basis,g.e));
    }],
    ['duplicate preserved-source evidence cannot inflate case population',async()=>{
      const g=await scenario();
      await assert.rejects(()=>D.makeImplementationReview(g.basis,g.entries,g.report,g.report.report_sha256,true,[...g.sourceEvidence,...g.sourceEvidence]));
    }]
  ];
}
for(const [name,fn] of preservedSourceIntegrationCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,D,P,assert,createObserver,bundleBody,
  remediationFixtures,mixedFixtures,mixedFleetFixtures,shadowReturnFixtures,hashText:text=>createHash('sha256').update(text).digest('hex')}))test(name,fn);
