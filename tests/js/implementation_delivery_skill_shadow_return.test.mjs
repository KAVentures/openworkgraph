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

export function shadowReturnCases({S,Z,L,B,F,R,C,M,Q,J,H,V,A,assert,createObserver,bundleBody,remediationFixtures,mixedFixtures,mixedFleetFixtures,hashText}){
  const {scenario,following,append,report,handoffSpec,p,repin}=mixedFleetFixtures({S,Z,L,B,F,R,C,M,Q,J,remediationFixtures,mixedFixtures});
  const obs=createObserver(hashText);
  const flags=Object.fromEntries(['project_identity_verified','operator_identity_verified','case_representativeness_verified',
    'case_source_association_verified','policy_compliance_verified','client_discovery_verified','client_permissions_verified',
    'skill_invocation_verified','business_outcome_verified','deployment_verified','execution_authorized',
    'external_sharing_authorized','actual_shadow_test_authorized','blindness_guaranteed'].map(k=>[k,false]));
  let fixture;
  async function setup(){
    if(fixture)return fixture;
    const g=await scenario(),inputs=await following(g),ledger=await append(g,g.ledger,{independent:true}),r=await report(g,ledger,inputs);
    const handoff=await J.makeShadowDesignHandoff(inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoffSpec(r),true);
    const bundle=g.f.inputs.order.original_project_bundle,audit=g.f.final,names=['Read'];
    const cases=await Promise.all(handoff.rows.map((x,i)=>({case_id:'case_'+i,skill_name:x.skill_name,case_type:'representative',
      task_sha256:hashText('/'+x.skill_name+' sample'),policy_record_sha256:p('6'),reviewed_tool_names_sha256:null,
      reviewed_tool_count:1,review_rubric_sha256:p('7'),source_check_spec_sha256:p('8'),case_review_sha256:p('9')})));
    for(const c of cases)c.reviewed_tool_names_sha256=await H.reviewedToolScopeDigest(names);
    const roster=await H.makeShadowCaseRoster(inputs,ledger,ledger.ledger_sha256,r,r.report_sha256,handoff,handoff.handoff_sha256,
      {reviewer_id:'case_reviewer',review_record_sha256:p('f'),cases},true);
    const basis={roster,rosterPin:roster.roster_sha256,handoff,handoffPin:handoff.handoff_sha256,bundle,bundlePin:bundle.bundle_sha256,
      collectionPin:bundle.handoff_sha256,audit,auditPin:audit.audit_sha256};
    const verified=await V.inspectCaseBasis(basis);
    const specs=[];
    for(const [i,c] of roster.cases.entries()){
      const skill=roster.skills.find(s=>s.skill_name===c.skill_name),entry=verified.checked.verified.find(v=>v.row.package_sha256===skill.desired_package_sha256),
        row=entry.row,m=entry.checked.manifest;
      const extraction=await S.seal('openworkgraph.native-skill-archive-extraction.v1',{inspection_sha256:row.inspection_sha256,
        archive_file_sha256:row.archive_file_sha256,package_sha256:row.package_sha256,name:m.name,exact_extracted_members_verified:true,
        installation_performed:false,source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,
        execution_authorized:false},'extraction_sha256');
      const stage={skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
        inspection_sha256:row.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true};
      const setup=await S.seal('openworkgraph.native-skill-project-receipt.v1',{operation:'review',package_sha256:row.package_sha256,
        packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,skill_relative_path:'.claude/skills/'+row.skill_name+'/SKILL.md',
        skill_sha256:skill.desired_skill_sha256,exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,
        client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,
        business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
      const setupFile=hashText(S.canonical(setup)+'\n');
      const plan=obs.prepare({capture_id:'00000000-0000-4000-8000-'+String(i+1).padStart(12,'0'),
        declared_client_version:'2.0.0',setup,setup_pin:setup.receipt_sha256,setup_file_sha256:setupFile,
        installed_skill_sha256:skill.desired_skill_sha256,project_path:'/local/project',task_text:'/'+c.skill_name+' sample',
        task_sha256:c.task_sha256,policy_record_sha256:c.policy_record_sha256,reviewed_tool_names:names,prepared_at_ms:1000,confirm_isolated:true});
      const preparation=await S.seal(V.PREPARATION,{...Object.fromEntries(['roster_sha256','shadow_design_handoff_sha256','project_id','bundle_sha256',
        'following_audit_sha256','following_capture_sha256','project_binding_sha256'].map(k=>[k,roster[k]])),...c,
        package_sha256:row.package_sha256,skill_sha256:skill.desired_skill_sha256,stage,setup_receipt:setup,
        setup_receipt_sha256:setup.receipt_sha256,setup_file_sha256:setupFile,observation_plan:plan,
        observation_plan_sha256:plan.plan_sha256,observation_plan_file_sha256:hashText(S.canonical(plan)+'\n'),hook_fragment_file_sha256:p('4'),
        exact_selected_project_audit_rechecked:true,fresh_read_only_setup_review_performed:true,native_observation_preparation_performed:true,
        client_started:false,settings_modified:false,project_change_performed:false,original_case_files_included:false,
        includes_private_instruction_text:false,coordinator_full_private_review_reconstructed:false,...flags},'preparation_sha256');
      const review=obs.review(plan,plan.plan_sha256,[],{closed_at_ms:2000,installed_skill_sha256_after:skill.desired_skill_sha256,
        output_file_sha256:p('5'),operator_confirmed_session_closed:true});
      const reviewJson=S.canonical(review)+'\n',reviewFilePin=hashText(reviewJson);
      const envelope=bundleBody(S.canonical,{plan,events:[],review,reviewJson,reviewFileSha:reviewFilePin});
      const observation={...envelope,bundle_sha256:await S.digest(envelope)};
      specs.push({preparation,preparationPin:preparation.preparation_sha256,observation,observationPin:observation.bundle_sha256,
        reviewPin:review.review_sha256,reviewFilePin,acceptance:null,reviewerId:'custodian',reviewRecordPin:p('3')});
    }
    fixture={basis,specs,names};return fixture;
  }
  async function withAcceptance(spec){
    const c=spec.preparation,a={reviewed_spec_sha256:p('0'),skill_sha256:c.skill_sha256,client_setup_sha256:c.setup_file_sha256,
      invocation_sha256:spec.reviewFilePin,output_sha256:p('5'),source_check_sha256:p('1'),source_state_sha256:p('2'),
      acceptance_rubric_sha256:c.review_rubric_sha256};
    const packet=await S.seal(A.PACKET,{items:[{blind_id:'blind_case',reference_description:'Opaque reference',importance:'standard',artifact_pins:a}],
      arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,execution_authorized:false,external_sharing_authorized:false},'packet_sha256');
    const returned=await A.makeReturn(packet,packet.packet_sha256,'independent_reviewer',[{blind_id:'blind_case',disposition:'unresolved'}],true);
    return {...spec,acceptance:{packet,packetPin:packet.packet_sha256,blindId:'blind_case',returned,returnPin:returned.return_sha256,
      source:null,sourcePin:null,associationReviewPin:p('e')}};
  }
  async function entry(basis,spec){const returned=await V.makeCaseReturn(basis,spec,true);return {returned,returnPin:returned.return_sha256,spec};}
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
