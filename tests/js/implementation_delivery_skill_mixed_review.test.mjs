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

export function mixedCases({S,Z,L,B,F,R,C,M,assert}){
  const {p,fixture,order,receiptFor,repin}=remediationFixtures({S,Z,L,B,F,R});
  const flags=keys=>Object.fromEntries(keys.split(' ').map(k=>[k,false]));
  const batchFlags=flags('project_isolation_verified client_stopped_verified client_permissions_verified client_discovery_verified skill_invocation_verified actual_installed_version_verified business_outcome_verified deployment_verified execution_authorized external_sharing_authorized');
  const mixedFlags={...batchFlags,...flags('project_identity_verified previous_package_identity_verified automatic_recovery_performed')};
  const versionFlags=flags('project_isolation_verified client_stopped_verified client_permissions_verified client_discovery_verified skill_invocation_verified business_outcome_verified external_side_effects_undone deployment_verified execution_authorized');
  const body=(d,key)=>Object.fromEntries(Object.entries(d).filter(([k])=>k!=='format'&&k!==key));
  async function make(){
    const f=await fixture(),{order:o}=await order(f),before=o.expected_project_audit;
    const checked=await B.inspectProjectBundle(o.original_project_bundle,o.bundle_sha256,o.handoff_sha256);
    const missing=o.operations.find(r=>r.action==='preview_missing_install'),upgrade=o.operations.find(r=>r.action==='preview_version_upgrade');
    const entry=checked.verified.find(e=>e.row.package_sha256===missing.desired_package_sha256),h=entry.row;
    const bp=await S.seal(C.PLAN,{bundle_sha256:o.bundle_sha256,handoff_sha256:o.handoff_sha256,intake_sha256:o.intake_sha256,
      project_id:o.project_id,client:o.client,operation_id:'1'.repeat(32),project_binding_sha256:before.project_binding_sha256,
      preflight_audit:before,candidate_package_sha256s:[h.package_sha256],selection_mode:'explicit',selected_package_sha256s:[h.package_sha256],
      operations:[{skill_name:h.skill_name,package_sha256:h.package_sha256,archive_file_sha256:h.archive_file_sha256,inspection_sha256:h.inspection_sha256,
        skill_relative_path:'.claude/skills/'+h.skill_name+'/SKILL.md',desired_skill_sha256:missing.desired_skill_sha256,
        desired_skill_bytes:missing.desired_skill_bytes,action:'install_missing_only'}],other_selected_package_count:1,project_change_performed:false,...batchFlags},'plan_sha256');
    const old=o.previous_packages.find(e=>e.package_sha256===upgrade.previous_package_sha256);
    const oldArchive=await Z.restoreArchive(old.material,old.archive_file_sha256,old.package_sha256);
    const newArchive=checked.verified.find(e=>e.row.package_sha256===upgrade.desired_package_sha256).checked;
    const path='claude/'+upgrade.skill_name+'/SKILL.md';
    function material(a){
      const m=a.manifest;
      return {package_sha256:m.package_sha256,packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,draft_sha256:m.draft_sha256,
        manifest_file_sha256:a.inspection.members['manifest.json'].sha256,skill_sha256:m.files[path].sha256,skill_bytes:m.files[path].bytes};
    }
    const vp=await S.seal(M.VERSION_PLAN,{operation:'upgrade',operation_id:'2'.repeat(32),name:upgrade.skill_name,project_binding_sha256:p('d'),
      skill_relative_path:'.claude/skills/'+upgrade.skill_name+'/SKILL.md',previous:material(oldArchive),following:material(newArchive),
      reviewed_diff:{previous_line_count:oldArchive.rendered_files[path].split('\n').length-1,following_line_count:newArchive.rendered_files[path].split('\n').length-1,
        diff_available:true,added_lines:1,removed_lines:1,diff_sha256:p('c')},rollback_of_receipt_sha256:null,project_change_performed:false,
      execution_authorized:false,deployment_verified:false},'plan_sha256');
    const initial=await receiptFor(o),preparation=await repin(initial,'preparation_sha256',{missing_batch_plan_sha256:bp.plan_sha256,
      operations:initial.operations.map(r=>({...r,preview_sha256:r.action==='preview_missing_install'?bp.plan_sha256:vp.plan_sha256}))});
    const inputs={order:o,orderPin:o.order_sha256,coordinatorPlanPin:o.plan_sha256,bundlePin:o.bundle_sha256,auditPin:o.expected_audit_sha256,
      preparation,preparationPin:preparation.preparation_sha256};
    async function after(a,pin){
      const rows=a.rows.map(r=>r.package_sha256===pin?{...r,state:'exact_desired_skill_bytes_present',current_skill_sha256:r.desired_skill_sha256,current_skill_bytes:r.desired_skill_bytes}:r);
      return S.seal(B.AUDIT,{...body(a,'audit_sha256'),rows,state_counts:Object.fromEntries(Object.keys(a.state_counts).map(s=>[s,rows.filter(r=>r.state===s).length]))},'audit_sha256');
    }
    const middle=await after(before,missing.desired_package_sha256),final=await after(middle,upgrade.desired_package_sha256);
    const steps=[missing,upgrade].map((r,i)=>{
      const prep=preparation.operations.find(x=>x.skill_name===r.skill_name);
      return {ordinal:i+1,kind:i?'upgrade':'missing_batch',step_directory:'step-00'+(i+1),preview_filename:prep.preview_filename,
        preview_sha256:prep.preview_sha256,preview_operation_id:prep.operation_id,operations:[{skill_name:r.skill_name,
          desired_package_sha256:r.desired_package_sha256,previous_package_sha256:r.previous_package_sha256,desired_skill_sha256:r.desired_skill_sha256,
          desired_skill_bytes:r.desired_skill_bytes}],expected_before_audit_sha256:(i?middle:before).audit_sha256,expected_after_audit_sha256:(i?final:middle).audit_sha256};
    });
    const plan=await S.seal(M.PLAN,{order_sha256:o.order_sha256,coordinator_plan_sha256:o.plan_sha256,preparation_sha256:preparation.preparation_sha256,
      bundle_sha256:o.bundle_sha256,handoff_sha256:o.handoff_sha256,intake_sha256:o.intake_sha256,project_id:o.project_id,client:o.client,
      operation_id:'3'.repeat(32),project_binding_sha256:before.project_binding_sha256,initial_audit_sha256:before.audit_sha256,
      expected_final_audit_sha256:final.audit_sha256,step_count:2,selected_operation_count:2,other_selected_package_count:0,steps,
      missing_batch_first:true,complete_selected_population_recheck_required:true,project_change_performed:false,includes_private_instruction_text:false,...mixedFlags},'plan_sha256');
    const staged=await S.seal(C.STAGED,{plan_sha256:bp.plan_sha256,bundle_sha256:o.bundle_sha256,operation_id:bp.operation_id,
      rows:preparation.stages.filter(r=>r.package_sha256===h.package_sha256),staged_package_count:1,project_change_performed:false,...batchFlags},'staged_sha256');
    const manifest=entry.checked.manifest;
    const individual=await S.seal(C.INDIVIDUAL,{operation:'install',package_sha256:h.package_sha256,packet_sha256:manifest.packet_sha256,
      proposal_sha256:manifest.proposal_sha256,skill_relative_path:bp.operations[0].skill_relative_path,skill_sha256:missing.desired_skill_sha256,
      exact_installed_file_checked:true,skill_present_after_operation:true,...flags('project_isolation_verified client_discovery_verified skill_invocation_verified client_permissions_verified deployment_verified business_outcome_verified execution_authorized')},'receipt_sha256');
    const br=await S.seal(C.COMPLETE,{plan_sha256:bp.plan_sha256,staged_sha256:staged.staged_sha256,bundle_sha256:o.bundle_sha256,
      handoff_sha256:o.handoff_sha256,intake_sha256:o.intake_sha256,project_id:o.project_id,operation_id:bp.operation_id,
      project_binding_sha256:before.project_binding_sha256,post_audit_sha256:middle.audit_sha256,installed_missing_skill_count:1,
      individual_receipts:[{package_sha256:individual.package_sha256,receipt_sha256:individual.receipt_sha256,skill_sha256:individual.skill_sha256,skill_relative_path:individual.skill_relative_path}],
      exact_selected_files_checked:true,other_selected_file_states_unchanged:true,existing_skill_overwrite_performed:false,existing_skill_removal_performed:false,
      project_change_performed:true,...batchFlags},'batch_receipt_sha256');
    const vr=await S.seal(M.VERSION_RECEIPT,{plan_sha256:vp.plan_sha256,operation:vp.operation,operation_id:vp.operation_id,name:vp.name,
      project_binding_sha256:vp.project_binding_sha256,previous_package_sha256:vp.previous.package_sha256,following_package_sha256:vp.following.package_sha256,
      previous_skill_sha256:vp.previous.skill_sha256,following_skill_sha256:vp.following.skill_sha256,rollback_of_receipt_sha256:null,
      exact_previous_bytes_checked:true,exact_replacement_bytes_checked:true,private_backup_retained:true,project_change_performed:true,...versionFlags},'receipt_sha256');
    const sr=await Promise.all([br.batch_receipt_sha256,vr.receipt_sha256].map((pin,i)=>M.expectedStepReceipt(plan,steps[i],pin)));
    const receipt=await M.expectedMixedReceipt(plan,sr);
    const fullDocs=[{ordinal:1,preview:bp,before_audit:before,after_audit:middle,nested_artifacts:{kind:'missing_batch',staged,individual_receipts:[individual],post_audit:middle,receipt:br},step_receipt:sr[0]},
      {ordinal:2,preview:vp,before_audit:middle,after_audit:final,nested_artifacts:{kind:'upgrade',receipt:vr},step_receipt:sr[1]}];
    async function bundle({completed=2,innerOnly=false,current=null}={}){
      const docs=fullDocs.map((d,i)=>i<completed?d:innerOnly&&i===completed?{...d,after_audit:null,step_receipt:null}:{...d,before_audit:null,after_audit:null,nested_artifacts:null,step_receipt:null});
      const finalReceipt=completed===2?receipt:null;
      const actual=current??[before,middle,final][completed];
      const inspection=await S.seal(M.INSPECTION,{plan_sha256:plan.plan_sha256,order_sha256:o.order_sha256,preparation_sha256:preparation.preparation_sha256,
        bundle_sha256:o.bundle_sha256,project_id:o.project_id,operation_id:plan.operation_id,project_binding_sha256:before.project_binding_sha256,
        journal_plan_status:'exact',steps_directory_status:'present',planned_step_count:2,exact_retained_step_receipt_count:completed,
        exact_retained_operation_receipt_count:completed+(innerOnly&&completed<2?1:0),
        steps:docs.map((d,i)=>({ordinal:i+1,kind:steps[i].kind,preview_sha256:steps[i].preview_sha256,before_audit_status:d.before_audit?'exact':'missing',
          after_audit_status:d.after_audit?'exact':'missing',operation_journal_status:d.nested_artifacts?'exact_retained_receipt':'missing',
          operation_receipt_sha256:d.nested_artifacts?(i?vr.receipt_sha256:br.batch_receipt_sha256):null,step_receipt_status:d.step_receipt?'exact':'missing',
          step_receipt_sha256:d.step_receipt?.step_receipt_sha256??null})),final_audit_status:finalReceipt?'exact':'missing',
        completion_receipt_status:finalReceipt?'present_without_independent_pin':'missing',completion_receipt_sha256:finalReceipt?.receipt_sha256??null,
        current_audit:actual,current_audit_sha256:actual.audit_sha256,current_exact_selected_operation_file_count:actual.rows.filter(r=>r.state==='exact_desired_skill_bytes_present').length,
        selected_operation_count:2,current_complete_selected_state_matches_expected_final:S.equal(actual,final),project_change_performed:false,
        includes_private_instruction_text:false,...mixedFlags},'inspection_sha256');
      return S.seal(M.BUNDLE,{order_sha256:o.order_sha256,coordinator_plan_sha256:o.plan_sha256,bundle_sha256:o.bundle_sha256,expected_audit_sha256:o.expected_audit_sha256,
        preparation_sha256:preparation.preparation_sha256,plan_sha256:plan.plan_sha256,inspection_sha256:inspection.inspection_sha256,project_id:o.project_id,
        preparation,plan,inspection,steps:docs,final_audit:finalReceipt?final:null,receipt:finalReceipt,contains_private_instruction_text:false,
        original_private_journal_included:false,original_private_order_included:false,project_change_performed:false,...mixedFlags},'review_bundle_sha256');
    }
    return {inputs,plan,bundle,before,middle,final,receipt};
  }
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
