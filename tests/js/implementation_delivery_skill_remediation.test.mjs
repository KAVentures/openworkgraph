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

export function remediationCases({S,Z,L,B,F,R,assert}){
  const p=n=>n.repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  const FLAGS={project_identity_verified:false,operator_identity_verified:false,actual_installed_version_verified:false,
    client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,
    business_outcome_verified:false,source_authenticity_verified:false,execution_authorized:false,external_sharing_authorized:false};
  const REMEDIATION_FLAGS={project_identity_verified:false,actual_installed_version_verified:false,previous_package_identity_verified:false,
    client_permissions_verified:false,client_discovery_verified:false,skill_invocation_verified:false,business_outcome_verified:false,
    deployment_verified:false,execution_authorized:false,external_sharing_authorized:false};
  const SAFETY={execution_authorized:false,deployment_verified:false,client_permissions_verified:false,
    external_sharing_authorized:false,source_authenticity_verified:false};
  const states=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes',
    'unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
  async function skill(name,body,draft){
    const manual='# '+name+' — shadow evaluation only\n\n'+body,skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
    const rendered_files={'CHATGPT_INSTRUCTIONS.md':manual,['claude/'+name+'/SKILL.md']:skill},files={},members={};
    for(const [path,text] of Object.entries(rendered_files)){
      const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    }
    const manifest=await S.seal(Z.PACKAGE,{name,packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),
      draft_sha256:draft,review_note_sha256:p('5'),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
    members['manifest.json']=enc.encode(S.canonical(manifest));const bytes=Z.canonicalZip(members);
    return {name,bytes,packagePin:manifest.package_sha256,archivePin:await Z.hashBytes(bytes),member:files['claude/'+name+'/SKILL.md']};
  }
  async function fixture({ambiguous=false,direct=true,unknown=false,stale=false,unsafe=false}={}){
    const old=await skill('invoice-review','Draft original invoice only. Ä 😀\n',p('4')),
      desired=await skill('invoice-review','Draft revised invoice and escalate exceptions. Ä 😀\n',p('6')),
      missing=await skill('customer-followup','Draft customer follow-up only.\n',p('7')),
      other=await skill('unrelated-skill','PRIVATE unrelated project instructions.\n',p('8'));
    let library=await L.emptyLibrary();
    const packages=[[old,'v1'],[desired,'v2'],[missing,'v1'],[other,'v1']];
    if(ambiguous)packages.push([await skill('invoice-review','Draft original invoice only. Ä 😀\n',p('9')),'alternate']);
    for(const [f,v] of packages)library=await L.addPackage(library,library.library_sha256,f.bytes,f.archivePin,f.packagePin,
      {family_id:f.name,version_label:v,owner_id:'private_owner',review_note:'PRIVATE library note'},true);
    if(direct)library=await L.addVersionEdge(library,library.library_sha256,{previous_package_sha256:old.packagePin,following_package_sha256:desired.packagePin,
      reviewer_id:'private_version_reviewer',review_record_sha256:p('a')},true);
    for(const [id,client] of [['project_a','claude_code'],['project_b','claude_code'],['project_c','chatgpt']]){
      library=await L.saveProject(library,library.library_sha256,{project_id:id,owner_id:'private_owner',client,environment:'isolated_shadow',scope_note:'PRIVATE project note'},true);
    }
    for(const [id,pkg] of [['project_a',desired],['project_a',missing],['project_b',other],['project_c',old]]){
      library=await L.selectPackage(library,library.library_sha256,{project_id:id,package_sha256:pkg.packagePin,
        assigned_by:'private_reviewer',assignment_review_sha256:p('b'),purpose:'isolated_shadow'},null,true);
    }
    const scope=await F.freezeFleetScope(library,library.library_sha256,{scope_id:'program_a',project_ids:['project_a','project_b','project_c'],
      opened_minute:100,maximum_return_age_minutes:60,scope_review_sha256:p('c')},true);
    let ledger=await F.makeFleetLedger(scope,scope.scope_sha256,[],true);
    for(const [id,run] of [['project_a','1'],['project_c','2']]){
      const project=scope.projects.find(p=>p.project_id===id);
      const request=await F.makeFleetAuditRequest(scope,scope.scope_sha256,id,true);
      const rows=project.packages.map(r=>{
        const isOld=r.skill_name==='invoice-review',state=id==='project_c'?states[5]:isOld?unsafe?states[4]:states[2]:states[1];
        return {skill_name:r.skill_name,package_sha256:r.package_sha256,desired_skill_sha256:r.desired_skill_sha256,desired_skill_bytes:r.desired_skill_bytes,
          state,current_skill_sha256:state===states[2]?unknown?p('e'):old.member.sha256:null,
          current_skill_bytes:state===states[2]?unknown?100:old.member.bytes:null};
      });
      const audit=await S.seal(B.AUDIT,{bundle_sha256:project.bundle_sha256,handoff_sha256:project.handoff_sha256,intake_sha256:project.intake_sha256,
        project_id:id,client:project.client,project_binding_sha256:project.client==='claude_code'?p('d'):null,
        selected_package_count:rows.length,rows,state_counts:Object.fromEntries(states.map(s=>[s,rows.filter(r=>r.state===s).length])),
        project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
        client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,...SAFETY},'audit_sha256');
      const capture=await S.seal(F.CAPTURE,{scope_sha256:scope.scope_sha256,request_sha256:request.request_sha256,project_id:id,operator_id:'operator_a',
        run_id:run.repeat(32),declared_capture_minute:110,audit,audit_sha256:audit.audit_sha256,fresh_local_read_declared:true,
        local_clock_independently_verified:false,includes_private_instruction_text:false,...FLAGS},'capture_sha256');
      const ret=await F.prepareFleetReturn(scope,scope.scope_sha256,capture,capture.capture_sha256,{declared_received_minute:120},true);
      ledger=await F.appendFleetReturn(ledger,ledger.ledger_sha256,scope,scope.scope_sha256,ret,ret.return_sha256,true);
    }
    const report=await F.reviewFleet(scope,scope.scope_sha256,ledger,ledger.ledger_sha256,stale?180:130,true);
    const inputs={library,libraryPin:library.library_sha256,scope,scopePin:scope.scope_sha256,ledger,ledgerPin:ledger.ledger_sha256,report,reportPin:report.report_sha256};
    const candidates=await R.makeRemediationCandidates(inputs,true);
    return {old,desired,missing,other,inputs,candidates};
  }
  const row=(f,id,name)=>f.candidates.rows.find(r=>r.project_id===id&&r.skill_name===name);
  const decision=(project_id,skill_name,action,previous_package_sha256=null)=>({project_id,skill_name,action,previous_package_sha256,decision_review_sha256:p('f')});
  async function plan(f,decisions=null){
    if(decisions===null)decisions=[decision('project_a','invoice-review','preview_version_upgrade',f.old.packagePin),
      decision('project_a','customer-followup','preview_missing_install'),decision('project_b','unrelated-skill','request_new_audit'),
      decision('project_c','invoice-review','manual_client_evaluation')];
    return R.makeRemediationPlan(f.inputs,f.candidates,f.candidates.candidates_sha256,{reviewer_id:'private_plan_reviewer',review_record_sha256:p('a'),decisions},true);
  }
  async function order(f,selected=null){
    const pp=await plan(f,selected),o=await R.makeProjectRemediationOrder(f.inputs,f.candidates,f.candidates.candidates_sha256,pp,pp.plan_sha256,'project_a',true);
    return {plan:pp,order:o};
  }
  async function repin(doc,key,updates){
    const body=Object.fromEntries(Object.entries(doc).filter(([k])=>k!==key)),value={...body,...updates};
    return {...value,[key]:await S.digest(value)};
  }
  async function receiptFor(o){
    const desired=o.original_project_bundle.handoff.packages,prior=o.previous_packages,by=new Map();
    for(const x of o.operations)by.set(x.desired_package_sha256,desired.find(p=>p.package_sha256===x.desired_package_sha256));
    for(const p of prior)by.set(p.package_sha256,p);
    const stages=[];
    for(const key of [...by.keys()].sort()){
      const q=by.get(key);
      const e=await S.seal('openworkgraph.native-skill-archive-extraction.v1',{inspection_sha256:q.inspection_sha256,
        archive_file_sha256:q.archive_file_sha256,package_sha256:q.package_sha256,name:q.skill_name,exact_extracted_members_verified:true,
        installation_performed:false,source_authenticity_verified:false,client_permissions_verified:false,deployment_verified:false,execution_authorized:false},'extraction_sha256');
      stages.push({skill_name:q.skill_name,package_sha256:q.package_sha256,archive_file_sha256:q.archive_file_sha256,
        inspection_sha256:q.inspection_sha256,extraction_sha256:e.extraction_sha256,exact_staged_package_verified:true});
    }
    const operations=o.operations.map(x=>{
      const missing=x.action==='preview_missing_install';
      return {skill_name:x.skill_name,action:x.action,desired_package_sha256:x.desired_package_sha256,previous_package_sha256:x.previous_package_sha256,
        following_package_directory:'packages/'+x.desired_package_sha256+'/package',
        previous_package_directory:x.previous_package_sha256?'packages/'+x.previous_package_sha256+'/package':null,
        preview_filename:missing?'missing-batch-plan.json':'upgrade-'+x.skill_name+'-plan.json',
        preview_sha256:missing?p('1'):p('2'),operation_id:(missing?'1':'2').repeat(32)};
    });
    return S.seal(R.PREPARATION,{order_sha256:o.order_sha256,plan_sha256:o.plan_sha256,bundle_sha256:o.bundle_sha256,expected_audit_sha256:o.expected_audit_sha256,
      project_id:o.project_id,selected_operation_count:operations.length,original_bundle_filename:'original-project-bundle.json',stages,
      missing_batch_plan_sha256:operations.some(x=>x.action==='preview_missing_install')?p('1'):null,
      upgrade_preview_count:operations.filter(x=>x.action==='preview_version_upgrade').length,operations,
      exact_current_selected_file_preflight_checked:true,exact_private_stages_checked:true,coordinator_full_private_plan_reconstructed:false,
      existing_preview_functions_used:true,project_change_performed:false,...REMEDIATION_FLAGS},'preparation_sha256');
  }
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
