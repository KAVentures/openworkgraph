import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
import * as R from '../../dashboard/implementation_delivery_skill_remediation.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

import {remediationFixtures} from './fixtures/implementation_delivery_skill_remediation.mjs';

export function remediationCases({S,Z,L,B,F,R,assert}){
  const {p,clone,fixture,row,decision,plan,order,repin,receiptFor}=remediationFixtures({S,Z,L,B,F,R});
  const cases=[
    ['unique retained matching predecessor requires direct reviewed edge',async()=>{
      const f=await fixture(),r=row(f,'project_a','invoice-review');
      assert.equal(r.reason,'unique_file_byte_match_with_direct_declared_review');
      assert.equal(r.unique_direct_reviewed_predecessor.package_sha256,f.old.packagePin);
      assert.equal(r.unique_direct_reviewed_predecessor.direct_review_record_sha256,p('a'));
      assert(r.allowed_review_actions.includes('preview_version_upgrade'));assert.equal(r.previous_package_identity_verified,false);
      assert.equal(f.candidates.assignment_count,4);assert.equal(f.candidates.missing_directory_absence_verified,false);
      assert(!S.canonical(f.candidates).includes('PRIVATE'));
    }],
    ['ambiguous identical file bytes must not infer old package version',async()=>{
      const f=await fixture({ambiguous:true}),r=row(f,'project_a','invoice-review');
      assert.equal(r.reason,'ambiguous_retained_file_byte_match');assert.equal(r.matching_retained_versions.length,2);
      assert.equal(r.unique_direct_reviewed_predecessor,null);assert(!r.allowed_review_actions.includes('preview_version_upgrade'));
      await assert.rejects(()=>plan(f,[decision('project_a','invoice-review','preview_version_upgrade',f.old.packagePin)]));
    }],
    ['no direct reviewed relationship, unknown current bytes and unsafe path restrict to manual review',async()=>{
      for(const options of [{direct:false},{unknown:true},{unsafe:true}]){
        const f=await fixture(options),r=row(f,'project_a','invoice-review');
        assert.equal(r.unique_direct_reviewed_predecessor,null);assert(!r.allowed_review_actions.includes('preview_version_upgrade'));
        assert(r.allowed_review_actions.includes('inspect_manually'));
      }
    }],
    ['missing file is only an eligible preview, stale and unsupported are not writes',async()=>{
      const f=await fixture(),missing=row(f,'project_a','customer-followup'),noReturn=row(f,'project_b','unrelated-skill'),manual=row(f,'project_c','invoice-review');
      assert(missing.allowed_review_actions.includes('preview_missing_install'));
      assert.equal(missing.declared_current_skill_sha256,null);assert.equal(f.candidates.missing_directory_absence_verified,false);
      assert(noReturn.allowed_review_actions.includes('request_new_audit'));assert(!noReturn.allowed_review_actions.some(a=>a.startsWith('preview_')));
      assert(manual.allowed_review_actions.includes('manual_client_evaluation'));assert(!manual.allowed_review_actions.some(a=>a.startsWith('preview_')));
      const s=await fixture({stale:true});
      assert(!s.candidates.rows.some(r=>r.allowed_review_actions.some(a=>a.startsWith('preview_'))));
    }],
    ['plan retains unselected denominator and explicit per-decision review',async()=>{
      const f=await fixture(),pp=await plan(f,[decision('project_a','customer-followup','preview_missing_install')]);
      assert.equal(pp.assignment_count,4);assert.equal(pp.selected_decision_count,1);assert.equal(pp.action_counts.not_selected,3);
      assert.equal(pp.preview_operation_count,1);assert.equal(pp.project_change_performed,false);
      await R.verifyRemediationPlan(pp,pp.plan_sha256,f.inputs,f.candidates,f.candidates.candidates_sha256);
      const bad=await repin(pp,'plan_sha256',{execution_authorized:true});
      await assert.rejects(()=>R.verifyRemediationPlan(bad,bad.plan_sha256,f.inputs,f.candidates,f.candidates.candidates_sha256));
    }],
    ['review refuses unsupported action, duplicate row, incorrect previous pin or missing review pin',async()=>{
      const f=await fixture(),d=decision('project_a','customer-followup','preview_missing_install');
      for(const decisions of [[],[d,d],[decision('project_b','unrelated-skill','preview_missing_install')],
        [decision('project_a','invoice-review','preview_version_upgrade',p('0'))],
        [decision('project_a','customer-followup','preview_missing_install',f.old.packagePin)],
        [{...d,decision_review_sha256:''}],[decision('unknown','invoice-review','defer')]]){
        await assert.rejects(()=>plan(f,decisions));
      }
    }],
    ['current library pin and original report must independently match exact scope',async()=>{
      const f=await fixture();
      const modified=await L.editMetadata(f.inputs.library,f.inputs.libraryPin,f.old.packagePin,
        {family_id:'invoice-review',version_label:'renamed',owner_id:'private_owner',review_note:''},true);
      await assert.rejects(()=>R.makeRemediationCandidates({...f.inputs,library:modified,libraryPin:modified.library_sha256},true));
      const forged=await repin(f.inputs.report,'report_sha256',{declared_current_exact_file_count:99});
      await assert.rejects(()=>R.makeRemediationCandidates({...f.inputs,report:forged,reportPin:forged.report_sha256},true));
    }],
    ['purpose-limited project order contains only original selected project and reviewed predecessor',async()=>{
      const f=await fixture(),{plan:pp,order:o}=await order(f);
      assert.equal(o.operations.length,2);assert.equal(o.previous_packages.length,1);
      assert.equal(o.previous_packages[0].package_sha256,f.old.packagePin);
      assert.equal(o.previous_packages[0].direct_version_review_sha256,p('a'));
      assert.equal(o.original_project_bundle.materials.length,2);assert.equal(o.contains_private_reviewed_instructions,true);
      for(const value of [f.other.packagePin,'PRIVATE unrelated project instructions','PRIVATE library note','PRIVATE project note','private_owner','private_plan_reviewer','private_version_reviewer','"project_b"','"project_c"'])assert(!S.canonical(o).includes(value));
      await R.inspectRemediationOrder(o,o.order_sha256,pp.plan_sha256,o.bundle_sha256,o.expected_audit_sha256);
      await R.verifyProjectRemediationOrder(o,o.order_sha256,f.inputs,f.candidates,f.candidates.candidates_sha256,pp,pp.plan_sha256);
      await assert.rejects(()=>R.makeProjectRemediationOrder(f.inputs,f.candidates,f.candidates.candidates_sha256,pp,pp.plan_sha256,'project_b',true));
    }],
    ['missing-only selected order excludes old versions not explicitly reviewed for preview',async()=>{
      const f=await fixture(),{order:o}=await order(f,[decision('project_a','customer-followup','preview_missing_install')]);
      assert.equal(o.previous_packages.length,0);assert.equal(o.operations.length,1);
      assert(!S.canonical(o).includes(f.old.packagePin));assert.equal(o.preparation_only,true);
    }],
    ['repinned extra, modified or substituted predecessor and unsafe action refused',async()=>{
      const f=await fixture(),{order:o}=await order(f),prev=clone(o.previous_packages[0]);
      const changed=clone(prev);changed.material.rendered_files['CHATGPT_INSTRUCTIONS.md']+='changed';
      for(const updates of [{previous_packages:[]},{previous_packages:[prev,prev]},{previous_packages:[changed]},
        {previous_packages:[{...prev,direct_version_review_sha256:p('0')}]},
        {operations:[{...o.operations[0],action:'preview_version_upgrade'},o.operations[1]]},
        {operations:o.operations.slice().reverse()},{execution_authorized:true},{full_library_included:true}]){
        const bad=await repin(o,'order_sha256',updates);
        await assert.rejects(()=>R.inspectRemediationOrder(bad,bad.order_sha256,o.plan_sha256,o.bundle_sha256,o.expected_audit_sha256));
      }
    }],
    ['expected project audit and all independent pins must match',async()=>{
      const f=await fixture(),{order:o}=await order(f);
      for(const [planPin,bundlePin,auditPin] of [[p('0'),o.bundle_sha256,o.expected_audit_sha256],
        [o.plan_sha256,p('0'),o.expected_audit_sha256],[o.plan_sha256,o.bundle_sha256,p('0')]]){
        await assert.rejects(()=>R.inspectRemediationOrder(o,o.order_sha256,planPin,bundlePin,auditPin));
      }
      const fake=await repin(o,'order_sha256',{project_id:'project_b'});
      await assert.rejects(()=>R.inspectRemediationOrder(fake,fake.order_sha256,o.plan_sha256,o.bundle_sha256,o.expected_audit_sha256));
    }],
    ['returned preparation receipt retains exact staged inventory and safe preview paths',async()=>{
      const f=await fixture(),{order:o}=await order(f),receipt=await receiptFor(o);
      const result=await R.inspectPreparationReceipt(receipt,receipt.preparation_sha256,o,o.order_sha256,o.plan_sha256,o.bundle_sha256,o.expected_audit_sha256);
      assert.equal(receipt.stages.length,3);assert.equal(receipt.upgrade_preview_count,1);
      assert.equal(result.original_preview_files_independently_recomputed,false);assert.equal(result.original_project_files_independently_read,false);
      for(const updates of [{stages:receipt.stages.slice(1)},{operations:[{...receipt.operations[0],preview_filename:'../escape.json'},receipt.operations[1]]},
        {operations:[receipt.operations[0],{...receipt.operations[1],operation_id:receipt.operations[0].operation_id}]},
        {missing_batch_plan_sha256:p('0')},{upgrade_preview_count:0},{project_change_performed:true}]){
        const bad=await repin(receipt,'preparation_sha256',updates);
        await assert.rejects(()=>R.inspectPreparationReceipt(bad,bad.preparation_sha256,o,o.order_sha256,o.plan_sha256,o.bundle_sha256,o.expected_audit_sha256));
      }
    }]
  ];
  return cases;
}
for(const [name,fn] of remediationCases({S,Z,L,B,F,R,assert}))test(name,fn);
