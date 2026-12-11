import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function bundleCases({S,Z,L,B,assert}){
  const p=n=>n.repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  const FLAGS={execution_authorized:false,deployment_verified:false,client_permissions_verified:false,external_sharing_authorized:false,source_authenticity_verified:false};
  const states=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes','unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
  async function packageFixture(name='invoice-review',body='Draft only. Ä 😀\n'){
    const manual='# '+name+' — shadow evaluation only\n\n'+body,skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
    const rendered_files={'CHATGPT_INSTRUCTIONS.md':manual,['claude/'+name+'/SKILL.md']:skill},files={},members={};
    for(const [path,text] of Object.entries(rendered_files)){
      const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    }
    const manifest=await S.seal(Z.PACKAGE,{name,packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),draft_sha256:p('4'),
      review_note_sha256:p('5'),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
    members['manifest.json']=enc.encode(S.canonical(manifest));
    const raw=Z.canonicalZip(members),archivePin=await Z.hashBytes(raw),checked=await Z.inspectArchive(raw,archivePin,manifest.package_sha256);
    return {raw,archivePin,packagePin:manifest.package_sha256,material:{manifest,rendered_files},checked};
  }
  async function repin(doc,key,overrides){
    const body=Object.fromEntries(Object.entries(doc).filter(([k])=>k!==key)),value={...body,...overrides};
    return {...value,[key]:await S.digest(value)};
  }
  function rowFor(f){
    const name=f.material.manifest.name;
    return {package_sha256:f.packagePin,archive_file_sha256:f.archivePin,inspection_sha256:f.checked.inspection.inspection_sha256,
      skill_name:name,version_label:'v1',assignment_review_sha256:p('8'),archive_filename:'owg-'+name+'-'+f.packagePin.slice(0,16)+'.zip'};
  }
  async function syntheticBundle(client='claude_code',fs=null){
    if(!fs)fs=[await packageFixture()];
    fs=fs.slice().sort((a,b)=>a.material.manifest.name<b.material.manifest.name?-1:1);
    const handoff=await S.seal(L.HANDOFF,{library_sha256:p('9'),project_id:'project_a',client,environment:'isolated_shadow',
      packages:fs.map(rowFor),package_selection_only:true,original_private_package_bytes_included:false,
      project_identity_verified:false,actual_installed_version_verified:false,deployment_verified:false,execution_authorized:false,
      external_sharing_authorized:false,actual_client_setup_verified:false,client_permissions_verified:false},'handoff_sha256');
    const bundle=await S.seal(B.BUNDLE,{handoff,handoff_sha256:handoff.handoff_sha256,
      materials:fs.map(f=>({package_sha256:f.packagePin,material:f.material})),contains_private_reviewed_instructions:true,
      other_project_material_included:false,full_library_included:false,approval_transferred:false,installation_performed:false,...FLAGS},'bundle_sha256');
    const checked=await B.inspectProjectBundle(bundle,bundle.bundle_sha256,handoff.handoff_sha256);
    return {bundle,handoff,checked,fs};
  }
  async function auditFor(f,override={}){
    const info=f.checked.inspection,rows=f.checked.verified.map(({row,checked})=>{
      const desired=checked.manifest.files['claude/'+row.skill_name+'/SKILL.md'];
      const supported=info.client==='claude_code';
      return {skill_name:row.skill_name,package_sha256:row.package_sha256,desired_skill_sha256:desired.sha256,desired_skill_bytes:desired.bytes,
        state:supported?'exact_desired_skill_bytes_present':'client_not_supported',current_skill_sha256:supported?desired.sha256:null,
        current_skill_bytes:supported?desired.bytes:null};
    });
    const finalRows=override.rows||rows;
    return S.seal(B.AUDIT,{bundle_sha256:info.bundle_sha256,handoff_sha256:info.handoff_sha256,intake_sha256:info.intake_sha256,
      project_id:info.project_id,client:info.client,project_binding_sha256:info.client==='claude_code'?p('a'):null,
      selected_package_count:rows.length,rows:finalRows,state_counts:Object.fromEntries(states.map(s=>[s,finalRows.filter(r=>r.state===s).length])),
      project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
      client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,...FLAGS,...override},'audit_sha256');
  }
  const input=(f)=>[f.bundle,f.bundle.bundle_sha256,f.handoff.handoff_sha256];
  const cases=[
    ['cross-language independent Python handoff, bundle, intake and audit pins',async()=>{
      const f=await syntheticBundle();
      assert.equal(f.handoff.handoff_sha256,'c79da9927ee421075b628fbe8075015f94378b6a557a86f320bef07c10c7c608');
      assert.equal(f.bundle.bundle_sha256,'ecf6aee077d224e117a83bf4e6bcae1b1553b8f586e64bf618d881d422665cbe');
      assert.equal(f.checked.inspection.intake_sha256,'5112b33a97584f3f6e2a786a07026f053622cbb24cf8f4014febefd0d43ef1b6');
      const audit=await auditFor(f);
      assert.equal(audit.audit_sha256,'03bf615b13da985644f2735e732873e0837a740263fe8ba88dfe63b7e49f5812');
      await B.inspectDeclaredProjectAudit(audit,audit.audit_sha256,...input(f));
    }],
    ['standalone recipient independently reconstructs exact selected ZIPs',async()=>{
      const a=await packageFixture(),b=await packageFixture('customer-followup','Draft customer follow-up.\n'),f=await syntheticBundle('claude_code',[b,a]);
      assert.equal(f.checked.verified.length,2);
      for(const fixture of [a,b]){
        const returned=await B.exportBundlePackage(...input(f),fixture.packagePin,true);
        assert(Z.sameBytes(returned.checked.bytes,fixture.raw));
        assert.equal(returned.row.archive_file_sha256,fixture.archivePin);
      }
      assert.equal(f.checked.inspection.sender_full_library_verified,false);
      assert.equal(f.checked.inspection.installation_performed,false);
      await B.verifyBundleIntake(f.checked.inspection,f.checked.inspection.intake_sha256,...input(f));
      await assert.rejects(()=>B.exportBundlePackage(...input(f),p('0'),true));
      await assert.rejects(()=>B.exportBundlePackage(...input(f),a.packagePin,false));
    }],
    ['actual library bundle exports only exact project-selected package materials',async()=>{
      const a=await packageFixture(),b=await packageFixture('other-workflow','PRIVATE unrelated workflow.\n');
      let lib=await L.emptyLibrary();
      for(const f of [a,b])lib=await L.addPackage(lib,lib.library_sha256,f.raw,f.archivePin,f.packagePin,
        {family_id:f.material.manifest.name,version_label:'v1',owner_id:'private_owner',review_note:'PRIVATE local note'},true);
      for(const id of ['project_a','project_b'])lib=await L.saveProject(lib,lib.library_sha256,
        {project_id:id,owner_id:'private_owner',client:'claude_code',environment:'isolated_shadow',scope_note:'PRIVATE project note'},true);
      for(const [id,f] of [['project_a',a],['project_b',b]])lib=await L.selectPackage(lib,lib.library_sha256,
        {project_id:id,package_sha256:f.packagePin,assigned_by:'private_reviewer',assignment_review_sha256:p('8'),purpose:'isolated_shadow'},null,true);
      const bundle=await B.makeProjectBundle(lib,lib.library_sha256,'project_a',true),raw=S.canonical(bundle);
      assert.equal(bundle.materials.length,1);assert.equal(bundle.materials[0].package_sha256,a.packagePin);
      for(const text of [b.packagePin,'PRIVATE unrelated workflow','PRIVATE local note','PRIVATE project note','private_owner','private_reviewer','project_b'])assert(!raw.includes(text));
      assert.equal(bundle.approval_transferred,false);
      await B.inspectProjectBundle(bundle,bundle.bundle_sha256,bundle.handoff_sha256);
      await assert.rejects(()=>B.makeProjectBundle(lib,lib.library_sha256,'project_a',false));
    }],
    ['wrong bundle or independent handoff pin and forged authority refused',async()=>{
      const f=await syntheticBundle();
      await assert.rejects(()=>B.inspectProjectBundle(f.bundle,p('0'),f.handoff.handoff_sha256));
      await assert.rejects(()=>B.inspectProjectBundle(f.bundle,f.bundle.bundle_sha256,p('0')));
      const forged=await repin(f.bundle,'bundle_sha256',{approval_transferred:true});
      await assert.rejects(()=>B.inspectProjectBundle(forged,forged.bundle_sha256,forged.handoff_sha256));
      const forged2=await repin(f.bundle,'bundle_sha256',{other_project_material_included:true});
      await assert.rejects(()=>B.inspectProjectBundle(forged2,forged2.bundle_sha256,forged2.handoff_sha256));
    }],
    ['missing, reordered, changed or extra selected materials refused',async()=>{
      const f=await syntheticBundle('claude_code',[await packageFixture(),await packageFixture('second-skill')]);
      const changed=clone(f.bundle.materials);changed[0].material.rendered_files['CHATGPT_INSTRUCTIONS.md']+='Changed.';
      for(const materials of [f.bundle.materials.slice(1),f.bundle.materials.slice().reverse(),[...f.bundle.materials,f.bundle.materials[0]],changed]){
        const forged=await repin(f.bundle,'bundle_sha256',{materials});
        await assert.rejects(()=>B.inspectProjectBundle(forged,forged.bundle_sha256,forged.handoff_sha256));
      }
    }],
    ['unsafe filename and duplicate skill names rejected even when handoff repinned',async()=>{
      const f=await syntheticBundle(),row=clone(f.handoff.packages[0]);row.archive_filename='../escape.zip';
      const bad=await repin(f.handoff,'handoff_sha256',{packages:[row]});
      await assert.rejects(()=>B.inspectStandaloneHandoff(bad,bad.handoff_sha256));
      const dup=await repin(f.handoff,'handoff_sha256',{packages:[f.handoff.packages[0],f.handoff.packages[0]]});
      await assert.rejects(()=>B.inspectStandaloneHandoff(dup,dup.handoff_sha256));
      const unsupported=await repin(f.handoff,'handoff_sha256',{client:'automatic_agent'});
      await assert.rejects(()=>B.inspectStandaloneHandoff(unsupported,unsupported.handoff_sha256));
    }],
    ['returned audit distinguishes exact bytes, different, missing and unreadable without deployment claim',async()=>{
      const f=await syntheticBundle('claude_code',[await packageFixture(),await packageFixture('second-skill'),await packageFixture('third-skill')]);
      const original=await auditFor(f),rows=clone(original.rows);
      rows[1]={...rows[1],state:'different_skill_bytes',current_skill_sha256:p('e'),current_skill_bytes:100};
      rows[2]={...rows[2],state:'missing_skill',current_skill_sha256:null,current_skill_bytes:null};
      const audit=await auditFor(f,{rows});
      const report=await B.reconcileDeclaredProjectAudit(audit,audit.audit_sha256,...input(f),true);
      assert.equal(report.selected_package_count,3);assert.equal(report.exact_declared_current_match_count,1);
      assert.equal(report.remaining_declared_attention_count,2);assert.equal(report.original_installed_files_independently_rechecked,false);
      assert.equal(report.deployment_verified,false);
      await assert.rejects(()=>B.reconcileDeclaredProjectAudit(audit,audit.audit_sha256,...input(f),false));
    }],
    ['audit refuses wrong desired pin, inconsistent observed exact status and misleading counts',async()=>{
      const f=await syntheticBundle(),audit=await auditFor(f),row=audit.rows[0];
      for(const rows of [[{...row,desired_skill_sha256:p('0')}],[{...row,current_skill_sha256:p('0')}],
        [{...row,state:'different_skill_bytes'}],[{...row,state:'missing_skill'}],[]]){
        const bad=await auditFor(f,{rows});
        await assert.rejects(()=>B.inspectDeclaredProjectAudit(bad,bad.audit_sha256,...input(f)));
      }
      const counts=await repin(audit,'audit_sha256',{state_counts:{...audit.state_counts,exact_desired_skill_bytes_present:0}});
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(counts,counts.audit_sha256,...input(f)));
      const forged=await repin(audit,'audit_sha256',{actual_installed_version_verified:true});
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(forged,forged.audit_sha256,...input(f)));
    }],
    ['audit selected population and independent retained lineage cannot be substituted',async()=>{
      const f=await syntheticBundle(),audit=await auditFor(f);
      const g=await syntheticBundle('claude_code',[await packageFixture('different-skill')]);
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(audit,audit.audit_sha256,...input(g)));
      const wrong=await repin(audit,'audit_sha256',{project_id:'project_b'});
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(wrong,wrong.audit_sha256,...input(f)));
      const extra=await repin(audit,'audit_sha256',{raw_project_path:'/private/path'});
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(extra,extra.audit_sha256,...input(f)));
    }],
    ['manual client audit explicitly unsupported with no filesystem binding or inferred installed state',async()=>{
      const f=await syntheticBundle('chatgpt'),audit=await auditFor(f);
      assert.equal(audit.project_binding_sha256,null);assert.equal(audit.rows[0].state,'client_not_supported');
      const report=await B.reconcileDeclaredProjectAudit(audit,audit.audit_sha256,...input(f),true);
      assert.equal(report.exact_declared_current_match_count,0);assert.equal(report.remaining_declared_attention_count,1);
      const forged=await repin(audit,'audit_sha256',{project_binding_sha256:p('a')});
      await assert.rejects(()=>B.inspectDeclaredProjectAudit(forged,forged.audit_sha256,...input(f)));
    }]
  ];
  return cases;
}
for(const [name,fn] of bundleCases({S,Z,L,B,assert}))test(name,fn);
