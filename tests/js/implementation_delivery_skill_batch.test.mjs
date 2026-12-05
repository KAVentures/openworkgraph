import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as C from '../../dashboard/implementation_delivery_skill_batch.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function batchCases({S,Z,L,B,C,assert}){
  const p=n=>n.repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  const SAFETY={execution_authorized:false,deployment_verified:false,client_permissions_verified:false,external_sharing_authorized:false,source_authenticity_verified:false};
  const FLAGS={project_isolation_verified:false,client_stopped_verified:false,client_permissions_verified:false,client_discovery_verified:false,
    skill_invocation_verified:false,actual_installed_version_verified:false,business_outcome_verified:false,deployment_verified:false,execution_authorized:false,external_sharing_authorized:false};
  const STATES=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes','unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
  const OP='1'.repeat(32);
  async function packageFixture(name='invoice-review'){
    const manual='# '+name+' — shadow evaluation only\n\nDraft only. Ä 😀\n',
      skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
    const rendered_files={'CHATGPT_INSTRUCTIONS.md':manual,['claude/'+name+'/SKILL.md']:skill},files={},members={};
    for(const [path,text] of Object.entries(rendered_files)){
      const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    }
    const manifest=await S.seal(Z.PACKAGE,{name,packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),draft_sha256:p('4'),
      review_note_sha256:p('5'),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
    members['manifest.json']=enc.encode(S.canonical(manifest));const raw=Z.canonicalZip(members);
    const archivePin=await Z.hashBytes(raw),packagePin=manifest.package_sha256,checked=await Z.inspectArchive(raw,archivePin,packagePin);
    return {row:{package_sha256:packagePin,archive_file_sha256:archivePin,inspection_sha256:checked.inspection.inspection_sha256,
      skill_name:name,version_label:'v1',assignment_review_sha256:p('8'),archive_filename:'owg-'+name+'-'+packagePin.slice(0,16)+'.zip'},
      material:{manifest,rendered_files},skill:files['claude/'+name+'/SKILL.md']};
  }
  async function repin(doc,key,overrides){
    const body=Object.fromEntries(Object.entries(doc).filter(([k])=>k!==key)),value={...body,...overrides};
    return {...value,[key]:await S.digest(value)};
  }
  function auditRow(f,state){
    const same=state===STATES[0],different=state===STATES[2];
    return {skill_name:f.row.skill_name,package_sha256:f.row.package_sha256,desired_skill_sha256:f.skill.sha256,desired_skill_bytes:f.skill.bytes,
      state,current_skill_sha256:same?f.skill.sha256:different?p('e'):null,current_skill_bytes:same?f.skill.bytes:different?100:null};
  }
  async function makeAudit(info,rows){
    return S.seal(B.AUDIT,{bundle_sha256:info.bundle_sha256,handoff_sha256:info.handoff_sha256,intake_sha256:info.intake_sha256,
      project_id:info.project_id,client:info.client,project_binding_sha256:p('a'),selected_package_count:rows.length,rows,
      state_counts:Object.fromEntries(STATES.map(s=>[s,rows.filter(r=>r.state===s).length])),
      project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
      client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,...SAFETY},'audit_sha256');
  }
  async function fixture(multi=false){
    const fs=[await packageFixture()];
    if(multi)fs.push(await packageFixture('unselected-skill'));
    const handoff=await S.seal(L.HANDOFF,{library_sha256:p('9'),project_id:'project_a',client:'claude_code',environment:'isolated_shadow',
      packages:fs.map(f=>f.row),package_selection_only:true,original_private_package_bytes_included:false,
      project_identity_verified:false,actual_installed_version_verified:false,deployment_verified:false,execution_authorized:false,
      external_sharing_authorized:false,actual_client_setup_verified:false,client_permissions_verified:false},'handoff_sha256');
    const bundle=await S.seal(B.BUNDLE,{handoff,handoff_sha256:handoff.handoff_sha256,
      materials:fs.map(f=>({package_sha256:f.row.package_sha256,material:f.material})),contains_private_reviewed_instructions:true,
      other_project_material_included:false,full_library_included:false,approval_transferred:false,installation_performed:false,...SAFETY},'bundle_sha256');
    const args={bundle,bundlePin:bundle.bundle_sha256,handoffPin:handoff.handoff_sha256};
    const checked=await B.inspectProjectBundle(bundle,args.bundlePin,args.handoffPin),info=checked.inspection;
    const f=fs[0],row=f.row,desired=f.skill,rel='.claude/skills/'+row.skill_name+'/SKILL.md';
    const pre=await makeAudit(info,fs.map((q,i)=>auditRow(q,i===0?STATES[1]:STATES[2])));
    const post=await makeAudit(info,fs.map((q,i)=>auditRow(q,i===0?STATES[0]:STATES[2])));
    const plan=await S.seal(C.PLAN,{bundle_sha256:args.bundlePin,handoff_sha256:args.handoffPin,intake_sha256:info.intake_sha256,
      project_id:info.project_id,client:info.client,operation_id:OP,project_binding_sha256:p('a'),preflight_audit:pre,
      candidate_package_sha256s:[row.package_sha256],selection_mode:'all_missing',selected_package_sha256s:[row.package_sha256],
      operations:[{skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
        inspection_sha256:row.inspection_sha256,skill_relative_path:rel,desired_skill_sha256:desired.sha256,desired_skill_bytes:desired.bytes,action:'install_missing_only'}],
      other_selected_package_count:fs.length-1,project_change_performed:false,...FLAGS},'plan_sha256');
    const extraction=await S.seal(C.EXTRACTION,{inspection_sha256:row.inspection_sha256,archive_file_sha256:row.archive_file_sha256,
      package_sha256:row.package_sha256,name:row.skill_name,exact_extracted_members_verified:true,installation_performed:false,
      source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,execution_authorized:false},'extraction_sha256');
    const staged=await S.seal(C.STAGED,{plan_sha256:plan.plan_sha256,bundle_sha256:args.bundlePin,operation_id:OP,
      rows:[{skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
        inspection_sha256:row.inspection_sha256,extraction_sha256:extraction.extraction_sha256,exact_staged_package_verified:true}],
      staged_package_count:1,project_change_performed:false,...FLAGS},'staged_sha256');
    const individual=await S.seal(C.INDIVIDUAL,{operation:'install',package_sha256:row.package_sha256,packet_sha256:p('1'),proposal_sha256:p('2'),
      skill_relative_path:rel,skill_sha256:desired.sha256,exact_installed_file_checked:true,skill_present_after_operation:true,
      project_isolation_verified:false,client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,
      deployment_verified:false,business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
    const receipt=await S.seal(C.COMPLETE,{plan_sha256:plan.plan_sha256,staged_sha256:staged.staged_sha256,bundle_sha256:args.bundlePin,
      handoff_sha256:args.handoffPin,intake_sha256:info.intake_sha256,project_id:info.project_id,operation_id:OP,project_binding_sha256:p('a'),
      post_audit_sha256:post.audit_sha256,installed_missing_skill_count:1,individual_receipts:[{package_sha256:row.package_sha256,
        receipt_sha256:individual.receipt_sha256,skill_sha256:desired.sha256,skill_relative_path:rel}],
      exact_selected_files_checked:true,other_selected_file_states_unchanged:true,existing_skill_overwrite_performed:false,
      existing_skill_removal_performed:false,project_change_performed:true,...FLAGS},'batch_receipt_sha256');
    const journal=await S.seal(C.INSPECTION,{plan_sha256:plan.plan_sha256,bundle_sha256:args.bundlePin,handoff_sha256:args.handoffPin,
      intake_sha256:info.intake_sha256,project_id:info.project_id,operation_id:OP,project_binding_sha256:p('a'),
      current_audit_sha256:post.audit_sha256,planned_install_count:1,journal_plan_status:'exact',staged_inventory_status:'exact',
      batch_receipt_status:'exact_independently_pinned_receipt',batch_receipt_sha256:receipt.batch_receipt_sha256,
      rows:[{skill_name:row.skill_name,package_sha256:row.package_sha256,stage_status:'exact',individual_receipt_status:'exact',
        individual_receipt_sha256:individual.receipt_sha256,current_file_state:STATES[0],current_skill_sha256:desired.sha256,desired_skill_sha256:desired.sha256}],
      exact_retained_stage_count:1,exact_retained_individual_receipt_count:1,current_exact_desired_file_count:1,
      automatic_recovery_performed:false,project_change_performed:false,...FLAGS},'inspection_sha256');
    const completion={staged,stagedPin:staged.staged_sha256,individualReceipts:[individual],postAudit:post,postAuditPin:post.audit_sha256,
      receipt,receiptPin:receipt.batch_receipt_sha256};
    return {fs,info,args:{...args,plan,planPin:plan.plan_sha256},plan,pre,post,staged,individual,receipt,journal,completion};
  }
  const reviewArgs=f=>({...f.args,journal:f.journal,journalPin:f.journal.inspection_sha256,completion:f.completion,
    currentAudit:f.post,currentAuditPin:f.post.audit_sha256,confirmed:true});
  const cases=[
    ['independent Python canonical batch plan, staged, receipt and journal pin compatibility',async()=>{
      const f=await fixture();
      assert.equal(f.pre.audit_sha256,'f4773905221ac295dfa8d8df4baa8cea4a7fb3fbf2c64202dd7fba7aa6e83824');
      assert.equal(f.plan.plan_sha256,'aa26dbb56579b55b3265dc2acb629648a87303d954cdd212bcc2d8384b45ab04');
      assert.equal(f.staged.staged_sha256,'4bfbfe62f75903d2cc3a92c263b39b24bee2270eb98c544449fd0475d85776d1');
      assert.equal(f.individual.receipt_sha256,'ec6ecb7953f1ca871ff2e2daddb2978e5dd62fcc662d2954d092deb94087e594');
      assert.equal(f.receipt.batch_receipt_sha256,'f4d8d7917e56df13d1d43bf407abd43d930c1d5410c0fb3c3d4d2aa4e0816044');
      assert.equal(f.journal.inspection_sha256,'71b68145572a664ed9f148007278e833e397a89e5938f285b052ee36b87d04a0');
      const report=await C.reconcileBatch(reviewArgs(f));assert.equal(report.original_completion_artifact_set_verified,true);
      assert.equal(report.original_current_audit_artifact_matched,true);assert.equal(report.original_project_files_independently_read,false);
      assert.equal(report.deployment_verified,false);assert.equal(report.execution_authorized,false);
    }],
    ['exact plan retains full preflight and only explicit absent candidates',async()=>{
      const f=await fixture(true),v=await C.inspectBatchPlan(f.plan,f.plan.plan_sha256,f.args.bundle,f.args.bundlePin,f.args.handoffPin);
      assert.equal(v.plan.preflight_audit.rows.length,2);assert.equal(v.plan.operations.length,1);
      assert.equal(v.plan.other_selected_package_count,1);assert.equal(v.audit.state_counts.different_skill_bytes,1);
      const invalid=await repin(f.plan,'plan_sha256',{candidate_package_sha256s:[f.fs[1].row.package_sha256]});
      await assert.rejects(()=>C.inspectBatchPlan(invalid,invalid.plan_sha256,f.args.bundle,f.args.bundlePin,f.args.handoffPin));
    }],
    ['forged authority, operation path, or changed selected population rejected',async()=>{
      const f=await fixture();
      for(const changes of [{execution_authorized:true},{operations:[{...f.plan.operations[0],skill_relative_path:'../escape'}]},
        {selected_package_sha256s:[]},{candidate_package_sha256s:[p('0')]},{project_binding_sha256:p('0')}]){
        const bad=await repin(f.plan,'plan_sha256',changes);
        await assert.rejects(()=>C.inspectBatchPlan(bad,bad.plan_sha256,f.args.bundle,f.args.bundlePin,f.args.handoffPin));
      }
    }],
    ['complete historical artifacts recompute exact original individual receipts',async()=>{
      const f=await fixture(true),verified=await C.inspectBatchCompletion({...f.args,...f.completion});
      assert.equal(verified.individualReceipts.length,1);assert.equal(verified.receipt.existing_skill_overwrite_performed,false);
      await assert.rejects(()=>C.inspectBatchCompletion({...f.args,...f.completion,individualReceipts:[]}));
      await assert.rejects(()=>C.inspectBatchCompletion({...f.args,...f.completion,individualReceipts:[{...f.individual,execution_authorized:0}]}));
      const forged=await repin(f.staged,'staged_sha256',{rows:[{...f.staged.rows[0],extraction_sha256:p('0')}]});
      await assert.rejects(()=>C.inspectBatchCompletion({...f.args,...f.completion,staged:forged,stagedPin:forged.staged_sha256}));
      await assert.rejects(()=>C.inspectBatchCompletion({...f.args,...f.completion,postAuditPin:p('0')}));
    }],
    ['complete historical receipt cannot hide changed nonselected files',async()=>{
      const f=await fixture(true),post=await makeAudit(f.info,[auditRow(f.fs[0],STATES[0]),auditRow(f.fs[1],STATES[1])]);
      const receipt=await repin(f.receipt,'batch_receipt_sha256',{post_audit_sha256:post.audit_sha256});
      await assert.rejects(()=>C.inspectBatchCompletion({...f.args,...f.completion,postAudit:post,postAuditPin:post.audit_sha256,receipt,receiptPin:receipt.batch_receipt_sha256}));
    }],
    ['interrupted after file write without receipt remains incomplete',async()=>{
      const f=await fixture(),row={...f.journal.rows[0],individual_receipt_status:'missing',individual_receipt_sha256:null};
      const journal=await repin(f.journal,'inspection_sha256',{rows:[row],exact_retained_individual_receipt_count:0,
        batch_receipt_status:'missing',batch_receipt_sha256:null});
      const report=await C.reconcileBatch({...f.args,journal,journalPin:journal.inspection_sha256,confirmed:true});
      assert.equal(report.current_declared_exact_file_count,1);assert.equal(report.exact_declared_individual_receipt_count,0);
      assert.equal(report.original_completion_artifact_set_verified,false);assert.equal(report.automatic_recovery_performed,false);
      await assert.rejects(()=>C.reconcileBatch({...f.args,journal,journalPin:journal.inspection_sha256,completion:f.completion,confirmed:true}));
    }],
    ['historical complete receipt remains separate from later changed file state',async()=>{
      const f=await fixture(),current=await makeAudit(f.info,[auditRow(f.fs[0],STATES[2])]);
      const journal=await repin(f.journal,'inspection_sha256',{current_audit_sha256:current.audit_sha256,current_exact_desired_file_count:0,
        rows:[{...f.journal.rows[0],current_file_state:STATES[2],current_skill_sha256:p('e')}]});
      const report=await C.reconcileBatch({...f.args,journal,journalPin:journal.inspection_sha256,completion:f.completion,
        currentAudit:current,currentAuditPin:current.audit_sha256,confirmed:true});
      assert.equal(report.original_completion_artifact_set_verified,true);assert.equal(report.current_declared_exact_file_count,0);
      assert.equal(report.remaining_declared_current_attention_count,1);assert.equal(report.original_current_audit_artifact_matched,true);
      await assert.rejects(()=>C.reconcileBatch({...f.args,journal,journalPin:journal.inspection_sha256,currentAudit:f.post,currentAuditPin:f.post.audit_sha256,confirmed:true}));
    }],
    ['journal count, row lineage, and impossible completed status are rejected',async()=>{
      const f=await fixture();
      for(const changes of [{current_exact_desired_file_count:0},{rows:[]},{batch_receipt_status:'missing'},
        {rows:[{...f.journal.rows[0],individual_receipt_sha256:p('0')}]},
        {rows:[{...f.journal.rows[0],stage_status:'missing'}],exact_retained_stage_count:0},
        {rows:[{...f.journal.rows[0],current_skill_sha256:p('0')}]},{automatic_recovery_performed:true}]){
        const bad=await repin(f.journal,'inspection_sha256',changes);
        await assert.rejects(()=>C.inspectBatchJournal({...f.args,journal:bad,journalPin:bad.inspection_sha256}));
      }
    }],
    ['missing current audit does not become independently verified observation',async()=>{
      const f=await fixture(),report=await C.reconcileBatch({...f.args,journal:f.journal,journalPin:f.journal.inspection_sha256,confirmed:true});
      assert.equal(report.original_current_audit_artifact_matched,false);assert.equal(report.original_completion_artifact_set_verified,false);
      await assert.rejects(()=>C.reconcileBatch({...f.args,journal:f.journal,journalPin:f.journal.inspection_sha256,currentAuditPin:p('a'),confirmed:true}));
      await assert.rejects(()=>C.reconcileBatch({...reviewArgs(f),confirmed:false}));
    }]
  ];
  return cases;
}
for(const [name,fn] of batchCases({S,Z,L,B,C,assert}))test(name,fn);
